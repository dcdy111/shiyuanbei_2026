from __future__ import annotations

import json
import re
from pathlib import Path

from pypdf import PdfReader


ROOT = Path(__file__).resolve().parents[2]
SOURCE_ROOT = ROOT / "materials" / "textbooks"
KB_ROOT = ROOT / "knowledge" / "textbooks"
PROCESSED_ROOT = ROOT / "knowledge" / "processed" / "pdf_text" / "textbooks"


VERSION_DIR_MAP = {
    "人教版": "人教版-人民教育出版社",
    "教科版": "教科版-教育科学出版社",
    "沪科技版": "沪科技版-上海科学技术出版社",
    "沪科教版": "沪科教版-上海科技教育出版社",
    "粤教版": "粤教版-广东教育出版社",
    "鲁科版": "鲁科版-山东科学技术出版社",
}


def parse_volume_from_filename(filename: str) -> str | None:
    match = re.search(r"物理(必修|选择性必修)\s*第([一二三])册", filename)
    if not match:
        return None
    return f"{match.group(1)}{match.group(2)}"


def clean_text(text: str) -> str:
    text = text.replace("\x00", " ")
    text = text.replace("\u3000", " ")
    text = text.replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_page_texts(pdf_path: Path) -> list[str]:
    reader = PdfReader(str(pdf_path))
    page_texts = []
    for page in reader.pages:
        text = page.extract_text() or ""
        page_texts.append(clean_text(text))
    return page_texts


def find_heading_candidates(page_texts: list[str]) -> list[dict]:
    pattern = re.compile(r"(第[一二三四五六七八九十0-9]+章[^\n]{0,30}|第[一二三四五六七八九十0-9]+节[^\n]{0,30})")
    results = []
    seen = set()
    for page_index, text in enumerate(page_texts, start=1):
        if not text:
            continue
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            for match in pattern.findall(line):
                candidate = clean_text(match)
                key = (candidate, page_index)
                if candidate and key not in seen:
                    seen.add(key)
                    results.append({"page": page_index, "heading": candidate})
    return results[:120]


def page_digest(page_texts: list[str]) -> list[dict]:
    pages = []
    for index, text in enumerate(page_texts, start=1):
        if text:
            pages.append({"page": index, "chars": len(text), "preview": text[:200]})
    return pages


def chunk_pages(page_texts: list[str], size: int = 8) -> list[dict]:
    chunks = []
    current_pages = []
    current_texts = []
    for page_index, text in enumerate(page_texts, start=1):
        if text:
            current_pages.append(page_index)
            current_texts.append(f"## 第 {page_index} 页\n\n{text}")
        if len(current_pages) >= size:
            chunks.append({"pages": current_pages[:], "text": "\n\n".join(current_texts).strip()})
            current_pages = []
            current_texts = []
    if current_pages:
        chunks.append({"pages": current_pages[:], "text": "\n\n".join(current_texts).strip()})
    return chunks


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content.strip() + "\n", encoding="utf-8")


def write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def build_digest_md(version: str, volume: str, pdf_path: Path, page_texts: list[str], headings: list[dict], pages: list[dict]) -> str:
    non_empty = [item for item in pages if item["chars"] > 0]
    lines = [
        f"# {version} {volume} 教材源摘要",
        "",
        "## 基本信息",
        "",
        f"- 教材版本：{version}",
        f"- 册别：{volume}",
        f"- 源 PDF：{pdf_path.name}",
        f"- 源路径：`{pdf_path}`",
        f"- 总页数：{len(page_texts)}",
        f"- 可抽取文本页数：{len(non_empty)}",
        "",
        "## 章节/小节候选标题",
        "",
    ]
    if headings:
        for item in headings[:40]:
            lines.append(f"- P{item['page']}：{item['heading']}")
    else:
        lines.append("- 当前未稳定识别出章节标题，可能需要后续补人工切分。")

    lines.extend(["", "## 页面文本预览", ""])
    for item in non_empty[:12]:
        preview = item["preview"].replace("\n", " ")
        lines.append(f"- P{item['page']}（{item['chars']} 字）：{preview}")
    if not non_empty:
        lines.append("- 当前未抽取到可用文本。")
    return "\n".join(lines)


def build_chunk_md(version: str, volume: str, pdf_path: Path, pages: list[int], text: str) -> str:
    return "\n".join(
        [
            f"# {version} {volume} 教材片段",
            "",
            "## 片段元数据",
            "",
            f"- 教材版本：{version}",
            f"- 册别：{volume}",
            f"- 源 PDF：{pdf_path.name}",
            f"- 页码范围：P{pages[0]}-P{pages[-1]}",
            "",
            "## 正文摘录",
            "",
            text,
        ]
    )


def main() -> None:
    manifest = []
    for version, folder_name in VERSION_DIR_MAP.items():
        source_dir = SOURCE_ROOT / folder_name
        if not source_dir.exists():
            continue
        version_root = KB_ROOT / version
        version_root.mkdir(parents=True, exist_ok=True)

        for pdf_path in sorted(source_dir.glob("*.pdf")):
            volume = parse_volume_from_filename(pdf_path.name)
            if not volume:
                continue

            volume_root = version_root / volume
            chunk_root = volume_root / "_source_chunks"
            processed_root = PROCESSED_ROOT / version / volume
            chunk_root.mkdir(parents=True, exist_ok=True)
            processed_root.mkdir(parents=True, exist_ok=True)

            digest_path = volume_root / "source_digest.md"
            page_index_path = processed_root / "page_index.json"
            if digest_path.exists() and page_index_path.exists():
                pages = json.loads(page_index_path.read_text(encoding="utf-8"))
                existing_chunks = sorted(chunk_root.glob("chunk-*.md"))
                if pages and any(item["chars"] > 0 for item in pages) and existing_chunks:
                    manifest.append(
                        {
                            "version": version,
                            "volume": volume,
                            "pdf": str(pdf_path),
                            "pageCount": len(pages),
                            "textPageCount": len([item for item in pages if item["chars"] > 0]),
                            "chunkCount": len(existing_chunks),
                        }
                    )
                    continue

            page_texts = extract_page_texts(pdf_path)
            headings = find_heading_candidates(page_texts)
            pages = page_digest(page_texts)
            chunks = chunk_pages(page_texts, size=8)

            write_text(volume_root / "source_digest.md", build_digest_md(version, volume, pdf_path, page_texts, headings, pages))
            write_json(volume_root / "source_pages.json", pages)
            write_json(volume_root / "source_headings.json", headings)

            for index, chunk in enumerate(chunks, start=1):
                chunk_name = f"chunk-{index:03d}.md"
                write_text(chunk_root / chunk_name, build_chunk_md(version, volume, pdf_path, chunk["pages"], chunk["text"]))

            write_text(processed_root / "full_text.txt", "\n\n".join(text for text in page_texts if text))
            write_json(processed_root / "page_index.json", pages)
            write_json(processed_root / "heading_candidates.json", headings)
            manifest.append(
                {
                    "version": version,
                    "volume": volume,
                    "pdf": str(pdf_path),
                    "pageCount": len(page_texts),
                    "textPageCount": len([item for item in pages if item["chars"] > 0]),
                    "chunkCount": len(chunks),
                }
            )

    write_json(PROCESSED_ROOT / "manifest.json", manifest)


if __name__ == "__main__":
    main()
