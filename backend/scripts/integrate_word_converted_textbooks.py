from __future__ import annotations

import json
import re
from pathlib import Path

from pypdf import PdfReader


ROOT = Path(__file__).resolve().parents[2]
KB_ROOT = ROOT / "knowledge" / "textbooks"
PROCESSED_ROOT = ROOT / "knowledge" / "processed" / "pdf_text" / "textbooks"
TMP_ROOT = ROOT / "tmp"
SOURCE_ROOT = ROOT / "materials" / "textbooks"

TARGETS = {
    "选择性必修二": {
        "tmp_name": "教科版-选择性必修二-word.txt",
        "pdf_name": "普通高中教科书·物理选择性必修 第二册.pdf",
    },
    "选择性必修三": {
        "tmp_name": "教科版-选择性必修三-word.txt",
        "pdf_name": "普通高中教科书·物理选择性必修 第三册.pdf",
    },
}


def clean_text(text: str) -> str:
    text = text.replace("\u3000", " ")
    text = re.sub(r"\r\n?", "\n", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_catalog_lines(text: str) -> tuple[list[str], list[str]]:
    chapters = []
    sections = []
    seen_chapters = set()
    seen_sections = set()
    chapter_re = re.compile(r"第\s*([一二三四五六七八九十0-9]+)章\s*([^\n]{1,30})")
    section_re = re.compile(r"^\s*([0-9]+)\s*[\.．·]\s*([^\d\n]{2,24})")
    toc_started = False
    toc_line_budget = 0

    for raw in text.splitlines()[:120]:
        line = raw.strip()
        if not line:
            continue
        if "主题一" in line or "主题二" in line or "反思" in line or "实验探究" in line:
            if toc_started:
                break
            continue
        for match in chapter_re.finditer(line):
            item = f"第{match.group(1)}章-{match.group(2).strip(' ·.。')}"
            if item not in seen_chapters:
                chapters.append(item)
                seen_chapters.add(item)
                toc_started = True
                toc_line_budget += 1
        sec = section_re.match(line)
        if sec:
            title = sec.group(2).strip(' ·.。')
            if len(title) < 2 or len(title) > 18:
                continue
            if any(token in title for token in ["图", "步骤", "比较", "如何", "实验", "某同学", "运用", "接通", "改变"]):
                continue
            item = f"{sec.group(1)}. {title}"
            if item not in seen_sections:
                sections.append(item)
                seen_sections.add(item)
                toc_started = True
                toc_line_budget += 1
        if toc_started and toc_line_budget >= 20:
                break
    return chapters[:20], sections[:40]


def chunk_by_lines(text: str, size: int = 80) -> list[str]:
    lines = [line for line in text.splitlines() if line.strip()]
    chunks = []
    for index in range(0, len(lines), size):
        chunks.append("\n".join(lines[index : index + size]))
    return chunks


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content.strip() + "\n", encoding="utf-8")


def write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    manifest_path = PROCESSED_ROOT / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else []
    manifest_map = {(item["version"], item["volume"]): item for item in manifest}
    source_dir = SOURCE_ROOT / "教科版-教育科学出版社"

    for volume, meta in TARGETS.items():
        tmp_txt = TMP_ROOT / meta["tmp_name"]
        if not tmp_txt.exists():
            continue
        pdf_path = source_dir / meta["pdf_name"]
        text = clean_text(tmp_txt.read_text(encoding="gbk", errors="ignore"))
        chapters, sections = extract_catalog_lines(text)
        chunks = chunk_by_lines(text, size=80)

        volume_root = KB_ROOT / "教科版" / volume
        chunk_root = volume_root / "_source_chunks"
        processed_root = PROCESSED_ROOT / "教科版" / volume
        chunk_root.mkdir(parents=True, exist_ok=True)
        processed_root.mkdir(parents=True, exist_ok=True)

        digest_lines = [
            f"# 教科版 {volume} Word 转换文本摘要",
            "",
            "## 基本信息",
            "",
            f"- 来源文件：{pdf_path.name}",
            "- 转换方式：本机 Word PDF 重排导出文本",
            f"- 总页数：{len(PdfReader(str(pdf_path)).pages)}",
            f"- 抽取章节数：{len(chapters)}",
            f"- 抽取小节数：{len(sections)}",
            "",
            "## 章节标题",
            "",
        ]
        digest_lines.extend([f"- {item}" for item in chapters] if chapters else ["- 待补"])
        digest_lines.extend(["", "## 小节标题", ""])
        digest_lines.extend([f"- {item}" for item in sections[:40]] if sections else ["- 待补"])

        catalog_lines = [
            f"# 教科版 {volume} 目录索引",
            "",
            "## 章节标题",
            "",
        ]
        catalog_lines.extend([f"- {item}" for item in chapters] if chapters else ["- 暂未识别出稳定章节标题"])
        catalog_lines.extend(["", "## 小节标题", ""])
        catalog_lines.extend([f"- {item}" for item in sections] if sections else ["- 暂未识别出稳定小节标题"])

        write_text(processed_root / "word_text.txt", text)
        write_text(volume_root / "source_digest.md", "\n".join(digest_lines))
        write_json(volume_root / "catalog_index.json", {"version": "教科版", "volume": volume, "chapters": chapters, "sections": sections})
        write_text(volume_root / "catalog.md", "\n".join(catalog_lines))
        write_json(volume_root / "source_pages.json", [{"page": idx + 1, "chars": len(chunk), "preview": chunk[:200]} for idx, chunk in enumerate(chunks)])
        write_json(volume_root / "source_headings.json", [{"heading": item} for item in chapters + sections])
        for old in chunk_root.glob("chunk-*.md"):
            old.unlink()
        for idx, chunk in enumerate(chunks, start=1):
            write_text(chunk_root / f"chunk-{idx:03d}.md", f"# 教科版 {volume} 文本片段\n\n{chunk}")

        manifest_map[("教科版", volume)] = {
            "version": "教科版",
            "volume": volume,
            "pdf": str(pdf_path),
            "pageCount": len(PdfReader(str(pdf_path)).pages),
            "textPageCount": len(chunks),
            "chunkCount": len(chunks),
            "extractionMode": "word_text",
        }

    write_json(manifest_path, sorted(manifest_map.values(), key=lambda item: (item["version"], item["volume"])))


if __name__ == "__main__":
    main()
