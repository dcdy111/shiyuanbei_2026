from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import fitz
from rapidocr_onnxruntime import RapidOCR
from pypdf import PdfReader


ROOT = Path(__file__).resolve().parents[2]
KB_ROOT = ROOT / "knowledge" / "textbooks"
SOURCE_ROOT = ROOT / "materials" / "textbooks"
PROCESSED_ROOT = ROOT / "knowledge" / "processed" / "pdf_text" / "textbooks"

TARGETS = {
    "教科版": {
        "folder": "教科版-教育科学出版社",
        "volumes": ["选择性必修二", "选择性必修三"],
    }
}
OCR_FRONT_PAGE_LIMIT = 18


def parse_volume_from_filename(filename: str) -> str | None:
    match = re.search(r"物理(必修|选择性必修)\s*第([一二三])册", filename)
    if not match:
        return None
    return f"{match.group(1)}{match.group(2)}"


def clean_text(text: str) -> str:
    text = text.replace("\u3000", " ")
    text = text.replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def run_ocr(pdf_path: Path, max_pages: int = OCR_FRONT_PAGE_LIMIT) -> list[str]:
    engine = RapidOCR()
    doc = fitz.open(pdf_path)
    page_texts = []
    for page_index, page in enumerate(doc):
        if page_index >= max_pages:
            break
        pix = page.get_pixmap(dpi=170, alpha=False)
        result, _ = engine(pix.tobytes("png"))
        if not result:
            page_texts.append("")
            continue
        text = "\n".join(item[1] for item in result)
        page_texts.append(clean_text(text))
    return page_texts


def page_digest(page_texts: list[str]) -> list[dict]:
    return [{"page": idx + 1, "chars": len(text), "preview": text[:200]} for idx, text in enumerate(page_texts)]


def heading_candidates(page_texts: list[str]) -> list[dict]:
    pattern = re.compile(r"(第\s*[一二三四五六七八九十0-9]+\s*章[^\n]{0,40}|[0-9]+\.[0-9]+\s*[^\n]{0,40})")
    items = []
    seen = set()
    for page_no, text in enumerate(page_texts, start=1):
        for line in text.splitlines():
            line = clean_text(line)
            for match in pattern.findall(line):
                value = clean_text(match)
                if value and (page_no, value) not in seen:
                    items.append({"page": page_no, "heading": value})
                    seen.add((page_no, value))
    return items[:160]


def chunk_pages(page_texts: list[str], size: int = 6) -> list[dict]:
    chunks = []
    pages = []
    texts = []
    for idx, text in enumerate(page_texts, start=1):
        if text:
            pages.append(idx)
            texts.append(f"## 第 {idx} 页\n\n{text}")
        if len(pages) >= size:
            chunks.append({"pages": pages[:], "text": "\n\n".join(texts)})
            pages, texts = [], []
    if pages:
        chunks.append({"pages": pages[:], "text": "\n\n".join(texts)})
    return chunks


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content.strip() + "\n", encoding="utf-8")


def write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def build_digest(version: str, volume: str, pdf_path: Path, page_texts: list[str], headings: list[dict], pages: list[dict]) -> str:
    lines = [
        f"# {version} {volume} 前置页 OCR 教材源摘要",
        "",
        "## 基本信息",
        "",
        f"- 教材版本：{version}",
        f"- 册别：{volume}",
        f"- 源 PDF：{pdf_path.name}",
        f"- OCR 范围：前 {len(page_texts)} 页",
        f"- OCR 文本页数：{len([p for p in pages if p['chars'] > 0])}",
        "",
        "## 章节/小节候选标题",
        "",
    ]
    for item in headings[:40]:
        lines.append(f"- P{item['page']}：{item['heading']}")
    if not headings:
        lines.append("- 暂未识别到稳定标题")
    lines.extend(["", "## 页面预览", ""])
    for item in [p for p in pages if p["chars"] > 0][:12]:
        lines.append(f"- P{item['page']}（{item['chars']} 字）：{item['preview'].replace(chr(10), ' ')}")
    return "\n".join(lines)


def main() -> None:
    manifest_path = PROCESSED_ROOT / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else []
    manifest_map = {(item["version"], item["volume"]): item for item in manifest}

    for version, config in TARGETS.items():
        source_dir = SOURCE_ROOT / config["folder"]
        for pdf_path in sorted(source_dir.glob("*.pdf")):
            volume = parse_volume_from_filename(pdf_path.name)
            if volume not in config["volumes"]:
                continue
            if len(sys.argv) > 1 and volume != sys.argv[1]:
                continue

            page_texts = run_ocr(pdf_path)
            pdf_page_count = len(PdfReader(str(pdf_path)).pages)
            headings = heading_candidates(page_texts)
            pages = page_digest(page_texts)
            chunks = chunk_pages(page_texts, size=6)

            volume_root = KB_ROOT / version / volume
            chunk_root = volume_root / "_source_chunks"
            processed_root = PROCESSED_ROOT / version / volume
            chunk_root.mkdir(parents=True, exist_ok=True)
            processed_root.mkdir(parents=True, exist_ok=True)

            write_text(volume_root / "source_digest.md", build_digest(version, volume, pdf_path, page_texts, headings, pages))
            write_json(volume_root / "source_pages.json", pages)
            write_json(volume_root / "source_headings.json", headings)
            for old_chunk in chunk_root.glob("chunk-*.md"):
                old_chunk.unlink()
            for index, chunk in enumerate(chunks, start=1):
                write_text(
                    chunk_root / f"chunk-{index:03d}.md",
                    "\n".join(
                        [
                            f"# {version} {volume} OCR 教材片段",
                            "",
                            f"- OCR 页码范围：P{chunk['pages'][0]}-P{chunk['pages'][-1]}",
                            "",
                            chunk["text"],
                        ]
                    ),
                )
            write_text(processed_root / "full_text.txt", "\n\n".join(text for text in page_texts if text))
            write_json(processed_root / "page_index.json", pages)
            write_json(processed_root / "heading_candidates.json", headings)
            manifest_map[(version, volume)] = {
                "version": version,
                "volume": volume,
                "pdf": str(pdf_path),
                "pageCount": pdf_page_count,
                "textPageCount": len([item for item in pages if item["chars"] > 0]),
                "chunkCount": len(chunks),
                "extractionMode": "ocr_front",
            }

    manifest_out = sorted(manifest_map.values(), key=lambda item: (item["version"], item["volume"]))
    write_json(manifest_path, manifest_out)


if __name__ == "__main__":
    main()
