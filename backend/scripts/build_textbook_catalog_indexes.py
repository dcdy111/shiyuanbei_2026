from __future__ import annotations

import json
import re
from pathlib import Path

from pypdf import PdfReader


ROOT = Path(__file__).resolve().parents[2]
KB_ROOT = ROOT / "knowledge" / "textbooks"
PROCESSED_ROOT = ROOT / "knowledge" / "processed" / "pdf_text" / "textbooks"
SOURCE_ROOT = ROOT / "materials" / "textbooks"
ACTIVE_VERSIONS = ["人教版", "教科版", "沪科技版", "沪科教版", "粤教版", "鲁科版"]
SOURCE_DIR_MAP = {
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


def find_pdf(version: str, volume: str) -> Path | None:
    source_dir = SOURCE_ROOT / SOURCE_DIR_MAP[version]
    for pdf_path in source_dir.glob("*.pdf"):
        if parse_volume_from_filename(pdf_path.name) == volume:
            return pdf_path
    return None


def load_page_count(version: str, volume: str) -> int:
    path = PROCESSED_ROOT / version / volume / "page_index.json"
    if path.exists():
        return len(json.loads(path.read_text(encoding="utf-8")))
    pdf_path = find_pdf(version, volume)
    if pdf_path:
        return len(PdfReader(str(pdf_path)).pages)
    return 0


def load_front_text(version: str, volume: str, max_chars: int = 12000) -> str:
    word_text = PROCESSED_ROOT / version / volume / "word_text.txt"
    if word_text.exists():
        return word_text.read_text(encoding="gbk", errors="ignore")[:max_chars]

    full_text = PROCESSED_ROOT / version / volume / "full_text.txt"
    if full_text.exists():
        return full_text.read_text(encoding="utf-8", errors="ignore")[:max_chars]

    pdf_path = find_pdf(version, volume)
    if not pdf_path:
        return ""
    reader = PdfReader(str(pdf_path))
    texts = []
    for index in range(min(15, len(reader.pages))):
        text = reader.pages[index].extract_text() or ""
        texts.append(text)
    return "\n".join(texts)[:max_chars]


def normalize_line(line: str) -> str:
    line = line.replace("\u3000", " ")
    line = re.sub(r"\s+", " ", line.strip())
    return line


def cleanup_title(text: str) -> str:
    text = re.sub(r"[·•…\.\-_/，,;；:\s]+$", "", text.strip())
    return text


def extract_catalog(version: str, volume: str) -> dict:
    front_text = load_front_text(version, volume)
    chapter_re = re.compile(r"第\s*([一二三四五六七八九十0-9]+)\s*章\s*([^\n]{1,40})")
    section_re = re.compile(r"^\s*([0-9]+)\s*[\.．·]\s*([^\d\n]{2,40})")
    chapters = []
    sections = []
    seen_chapters = set()
    seen_sections = set()
    reject_tokens = ["m/s", "km", "cm", "mm", "N", "kg", "×10", "图", "表", "速度", "位移", "质量", "半径"]

    for raw_line in front_text.splitlines():
        line = normalize_line(raw_line)
        if not line:
            continue
        if any(token in line for token in reject_tokens):
            continue
        if "章" in line:
            for match in chapter_re.finditer(line):
                chapter_no, title = match.groups()
                title = cleanup_title(title)
                if len(title) < 2:
                    continue
                item = f"第{chapter_no}章-{title}"
                if item not in seen_chapters:
                    chapters.append(item)
                    seen_chapters.add(item)
        sec_match = section_re.match(line)
        if sec_match:
            sec_no, title = sec_match.groups()
            title = cleanup_title(title)
            if 2 <= len(title) <= 24 and title not in {"元", "后"}:
                item = f"{sec_no}. {title}"
                if item not in seen_sections:
                    sections.append(item)
                    seen_sections.add(item)

    return {
        "version": version,
        "volume": volume,
        "pageCount": load_page_count(version, volume),
        "chapters": chapters[:30],
        "sections": sections[:80],
    }


def build_catalog_md(data: dict) -> str:
    lines = [
        f"# {data['version']} {data['volume']} 目录索引",
        "",
        "## 章节标题",
        "",
    ]
    if data["chapters"]:
        for item in data["chapters"]:
            lines.append(f"- {item}")
    else:
        lines.append("- 暂未自动识别出稳定章节标题")

    lines.extend(["", "## 小节标题", ""])
    if data["sections"]:
        for item in data["sections"]:
            lines.append(f"- {item}")
    else:
        lines.append("- 暂未自动识别出稳定小节标题")
    return "\n".join(lines)


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content.strip() + "\n", encoding="utf-8")


def write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    for version in ACTIVE_VERSIONS:
        version_root = KB_ROOT / version
        if not version_root.exists():
            continue
        for volume_dir in sorted([p for p in version_root.iterdir() if p.is_dir() and not p.name.startswith("_")]):
            data = extract_catalog(version, volume_dir.name)
            write_json(volume_dir / "catalog_index.json", data)
            write_text(volume_dir / "catalog.md", build_catalog_md(data))


if __name__ == "__main__":
    main()
