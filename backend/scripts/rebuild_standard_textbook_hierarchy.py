from __future__ import annotations

import argparse
import json
import re
import shutil
import time
from pathlib import Path

from pypdf import PdfReader


ROOT = Path(__file__).resolve().parents[2]
KB_ROOT = ROOT / "knowledge" / "textbooks"
PROCESSED_ROOT = ROOT / "knowledge" / "processed" / "pdf_text" / "textbooks"
MANIFEST_PATH = PROCESSED_ROOT / "manifest.json"

TARGET_VERSIONS = ["沪科教版", "沪科技版", "人教版", "粤教版", "鲁科版"]
TOC_PAGE_SCAN_LIMIT = 16
TITLE_SCAN_WINDOW = 900
CHUNK_SIZE = 1200

MANUAL_SECTION_PAGE_RANGES = {
    ("粤教版", "必修一", "第二章-匀变速直线运动", "第五节-匀变速直线运动与汽车安全行驶"): (65, 73),
    ("粤教版", "必修二", "第三章-万有引力定律", "第四节-宇宙速度与航天"): (74, 85),
    ("粤教版", "选择性必修一", "第一章-动量和动量守恒定律", "第六节-自然界中的守恒定律"): (28, 41),
    ("粤教版", "选择性必修一", "第二章-机械振动", "第五节-受迫振动-共振"): (61, 71),
    ("粤教版", "选择性必修一", "第三章-机械波", "第一节-机械波的产生和传播"): (77, 81),
    ("粤教版", "选择性必修一", "第三章-机械波", "第二节-机械波的描述"): (82, 86),
    ("粤教版", "选择性必修一", "第三章-机械波", "第三节-机械波的传播现象"): (87, 91),
    ("粤教版", "选择性必修一", "第三章-机械波", "第四节-多普勒效应"): (92, 97),
    ("粤教版", "选择性必修一", "第四章-光及其应用", "第一节-光的折射定律"): (99, 102),
    ("粤教版", "选择性必修一", "第四章-光及其应用", "第二节-测定介质的折射率"): (103, 108),
    ("粤教版", "选择性必修一", "第四章-光及其应用", "第三节-光的全反射与光纤技术"): (109, 115),
    ("粤教版", "选择性必修一", "第四章-光及其应用", "第四节-光的干涉"): (116, 123),
    ("粤教版", "选择性必修一", "第四章-光及其应用", "第五节-用双缝干涉实验测定光的波长"): (124, 124),
    ("粤教版", "选择性必修一", "第四章-光及其应用", "第六节-光的衍射和偏振"): (125, 129),
    ("粤教版", "选择性必修一", "第四章-光及其应用", "第七节-激光"): (130, 138),
}


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content.strip() + "\n", encoding="utf-8")


def write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def normalize_text(value: str) -> str:
    return re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]+", "", value or "")


def compact_space(value: str) -> str:
    value = value.replace("\u3000", " ").replace("\ufeff", "")
    value = re.sub(r"[ \t]+", " ", value)
    return value.strip()


def clean_title_line(line: str) -> str:
    line = re.sub(r"[\x00-\x1f\x7f]", "", line)
    line = compact_space(line)
    line = re.sub(r"[·•\.…·\s]{2,}\d+\s*$", "", line)
    line = re.sub(r"[·•\.…\s]+$", "", line)
    line = re.sub(r"[/／]\s*\d+\s*$", "", line)
    line = re.sub(r"\s+\d+\s*$", "", line)
    line = re.sub(r"[^\u4e00-\u9fffA-Za-z0-9\.\-\s（）()：:、，,《》“”‘’]+", "", line)
    line = line.strip(" .·•…-—_")
    return line


def section_dir_name(title: str) -> str:
    title = clean_title_line(title)
    title = title.replace("——", "-").replace("—", "-")
    title = re.sub(r"^\s*(\d+)\.(\d+)\s*", r"\1.\2-", title)
    title = re.sub(r"^\s*(\d+)\.\s*", r"\1-", title)
    title = re.sub(r"^第\s*([一二三四五六七八九十0-9]+)\s*节\s*", r"第\1节-", title)
    title = re.sub(r"\s+", "-", title)
    title = re.sub(r"-{2,}", "-", title)
    return title.strip("-")


def chapter_dir_name(title: str) -> str:
    title = clean_title_line(title)
    title = title.replace("——", "-").replace("—", "-")
    title = re.sub(r"^第\s*([一二三四五六七八九十0-9]+)\s*章\s*", r"第\1章-", title)
    title = re.sub(r"\s+", "-", title)
    title = re.sub(r"-{2,}", "-", title)
    return title.strip("-")


def body_title(title: str) -> str:
    title = clean_title_line(title)
    title = re.sub(r"^第\s*[一二三四五六七八九十0-9]+\s*章\s*", "", title)
    title = re.sub(r"^第\s*[一二三四五六七八九十0-9]+\s*节\s*", "", title)
    title = re.sub(r"^\d+\.\d+\s*", "", title)
    title = re.sub(r"^\d+\.\s*", "", title)
    return title.strip(" -")


def title_keys(title: str) -> list[str]:
    keys = []
    cleaned = clean_title_line(title)
    body = body_title(cleaned)
    for item in [cleaned, body]:
        norm = normalize_text(item)
        if norm and norm not in keys:
            keys.append(norm)
    return keys


def detect_toc_range(page_texts: list[str]) -> tuple[int, int]:
    def looks_like_toc_page(text: str) -> bool:
        lines = [compact_space(line) for line in (text or "").splitlines() if compact_space(line)]
        score = 0
        for line in lines:
            compact = re.sub(r"\s+", "", line)
            if "目录" in compact:
                score += 3
            if re.match(r"^(第\s*[一二三四五六七八九十0-9]+\s*章)", line):
                score += 2
            if re.match(r"^(第\s*[一二三四五六七八九十0-9]+\s*节)", line):
                score += 2
            if re.match(r"^(\d+\.\d+|\d+\.)", line):
                score += 2
            if re.search(r"[·•\.…]{3,}", line) and re.search(r"\d+\s*$", line):
                score += 1
        return score >= 5

    for idx, text in enumerate(page_texts[:TOC_PAGE_SCAN_LIMIT]):
        compact = re.sub(r"\s+", "", text or "").upper()
        if "目录" in compact or "CONTENTS" in compact:
            end = idx + 1
            while end < min(idx + 6, len(page_texts)) and looks_like_toc_page(page_texts[end]):
                end += 1
            return idx, end
    return 0, min(6, len(page_texts))


def extract_standalone_page_numbers(line: str) -> list[int]:
    if re.fullmatch(r"[0-9\s]+", line.strip()) and any(ch.isdigit() for ch in line):
        return [int(num) for num in re.findall(r"\d+", line)]
    return []


def parse_toc_entries(version: str, volume: str, toc_texts: list[str]) -> list[dict]:
    entries: list[dict] = []
    deferred_pages: list[int] = []
    seen = set()

    for text in toc_texts:
        for raw in text.splitlines():
            line = compact_space(raw)
            if not line:
                continue
            deferred_pages.extend(extract_standalone_page_numbers(line))

            chapter_match = re.match(r"^(第\s*[一二三四五六七八九十0-9]+\s*章)\s*(.+?)\s*(\d+)?$", line)
            if chapter_match:
                title = clean_title_line(f"{chapter_match.group(1)} {chapter_match.group(2)}")
                if len(title) >= 4 and title not in seen:
                    page = int(chapter_match.group(3)) if chapter_match.group(3) else None
                    entries.append({"type": "chapter", "title": title, "page": page})
                    seen.add(title)
                continue

            section_match = re.match(r"^(第\s*[一二三四五六七八九十0-9]+\s*节)\s*(.+?)\s*(\d+)?$", line)
            if section_match:
                title = clean_title_line(f"{section_match.group(1)} {section_match.group(2)}")
                if len(title) >= 4 and title not in seen:
                    page = int(section_match.group(3)) if section_match.group(3) else None
                    entries.append({"type": "section", "title": title, "page": page})
                    seen.add(title)
                continue

            numbered_match = re.match(r"^(\d+\.\d+)\s*[—\-–]?\s*(.+?)\s*(\d+)?$", line)
            if numbered_match:
                title = clean_title_line(f"{numbered_match.group(1)} {numbered_match.group(2)}")
                if len(body_title(title)) >= 2 and title not in seen:
                    page = int(numbered_match.group(3)) if numbered_match.group(3) else None
                    entries.append({"type": "section", "title": title, "page": page})
                    seen.add(title)
                continue

            dotted_match = re.match(r"^(\d+)\.\s*(.+?)\s*(\d+)?$", line)
            if dotted_match:
                title = clean_title_line(f"{dotted_match.group(1)}. {dotted_match.group(2)}")
                if len(body_title(title)) >= 2 and title not in seen:
                    page = int(dotted_match.group(3)) if dotted_match.group(3) else None
                    entries.append({"type": "section", "title": title, "page": page})
                    seen.add(title)
                continue

    pending = [item for item in entries if item["page"] is None]
    if pending and len(deferred_pages) >= len(pending):
        for item, page in zip(pending, deferred_pages):
            item["page"] = page

    cleaned: list[dict] = []
    for item in entries:
        title = item["title"]
        if item["type"] == "chapter":
            if "通过探究" in title or "将要学习" in title or len(body_title(title)) < 2:
                continue
        if item["type"] == "section":
            body = body_title(title)
            if len(body) < 2:
                continue
            if any(token in body for token in ["目录", "学业要求", "本章小结", "家庭作业与活动"]):
                continue
        cleaned.append(item)

    # 人教版与部分版本的 catalog 提取里会混入题目语句，这里只保留 toc 前段的稳定节标题
    if version == "人教版":
        stable = []
        current_chapter = 0
        for item in cleaned:
            if item["type"] == "chapter":
                current_chapter += 1
                stable.append(item)
                continue
            if item["type"] == "section" and current_chapter and re.match(r"^\d+\.", item["title"]):
                stable.append(item)
        cleaned = stable

    return cleaned


def group_toc(entries: list[dict]) -> list[dict]:
    chapters: list[dict] = []
    current: dict | None = None
    for item in entries:
        if item["type"] == "chapter":
            current = {"title": chapter_dir_name(item["title"]), "raw_title": item["title"], "sections": [], "toc_page": item.get("page")}
            chapters.append(current)
            continue
        if item["type"] == "section" and current is not None:
            current["sections"].append({"title": section_dir_name(item["title"]), "raw_title": item["title"], "toc_page": item.get("page")})
    return [chapter for chapter in chapters if chapter["sections"]]


def resolve_toc_structure(entries: list[dict], page_texts: list[str], body_start_page: int) -> list[dict]:
    chapters = group_toc(entries)
    for chapter in chapters:
        chapter["body_page"] = find_page_for_title(page_texts, chapter["raw_title"], body_start_page)
        chapter_page = chapter["body_page"]
        resolved_sections = []
        for section in chapter["sections"]:
            section_page = find_page_for_title(page_texts, section["raw_title"], chapter_page)
            resolved_sections.append({**section, "body_page": section_page})
        resolved_sections.sort(key=lambda item: (item["body_page"], item["title"]))
        chapter["sections"] = resolved_sections
    chapters.sort(key=lambda item: (item["body_page"], item["title"]))
    return [chapter for chapter in chapters if chapter["sections"]]


def load_heading_candidates(version: str, volume: str) -> list[dict]:
    path = PROCESSED_ROOT / version / volume / "heading_candidates.json"
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def find_page_for_title_in_range(page_texts: list[str], title: str, start_index: int, end_index: int | None) -> int:
    stop = len(page_texts) if end_index is None else min(end_index, len(page_texts))
    keys = title_keys(title)
    for idx in range(start_index, stop):
        top = normalize_text(page_texts[idx][:TITLE_SCAN_WINDOW])
        for key in keys:
            if key and key in top:
                return idx
    for idx in range(start_index, stop):
        full = normalize_text(page_texts[idx])
        for key in keys:
            if key and key in full:
                return idx
    return start_index


def find_page_for_title_top_in_range(page_texts: list[str], title: str, start_index: int, end_index: int | None, window: int = 320) -> int:
    stop = len(page_texts) if end_index is None else min(end_index, len(page_texts))
    keys = title_keys(title)
    for idx in range(max(0, start_index), stop):
        top = normalize_text(page_texts[idx][:window])
        for key in keys:
            if key and key in top:
                return idx
    return max(0, start_index)


def extract_chapter_number(title: str) -> str:
    match = re.search(r"第\s*([一二三四五六七八九十0-9]+)\s*章", title)
    return match.group(1) if match else title


def chapter_sort_value(title: str) -> int:
    raw = extract_chapter_number(title)
    if raw.isdigit():
        return int(raw)
    mapping = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}
    if raw in mapping:
        return mapping[raw]
    if len(raw) == 2 and raw.startswith("十") and raw[1] in mapping:
        return 10 + mapping[raw[1]]
    if len(raw) == 2 and raw.endswith("十") and raw[0] in mapping:
        return mapping[raw[0]] * 10
    if len(raw) == 3 and raw[1] == "十" and raw[0] in mapping and raw[2] in mapping:
        return mapping[raw[0]] * 10 + mapping[raw[2]]
    return 999


def resolve_yuejiao_structure(volume: str, entries: list[dict], page_texts: list[str], body_start_page: int) -> list[dict]:
    chapters = group_toc(entries)
    for chapter in chapters:
        first_section_title = chapter["sections"][0]["raw_title"] if chapter["sections"] else chapter["raw_title"]
        first_section_page = find_page_for_title(page_texts, first_section_title, body_start_page)
        chapter["body_page"] = max(body_start_page, first_section_page - 1)

    chapters.sort(key=lambda item: chapter_sort_value(item["raw_title"]))

    for idx, chapter in enumerate(chapters):
        next_chapter_page = chapters[idx + 1]["body_page"] if idx + 1 < len(chapters) else None
        resolved_sections = []
        cursor = chapter["body_page"]
        for section in chapter["sections"]:
            section_page = find_page_for_title_in_range(page_texts, section["raw_title"], cursor, next_chapter_page)
            resolved_sections.append({**section, "body_page": section_page})
            cursor = max(cursor, section_page + 1)
        chapter["sections"] = resolved_sections

    return [chapter for chapter in chapters if chapter["sections"]]


def resolve_luke_structure(volume: str, entries: list[dict], page_texts: list[str], body_start_page: int) -> list[dict]:
    heading_candidates = load_heading_candidates("鲁科版", volume)
    chapter_page_map = {}
    for item in heading_candidates:
        heading = item.get("heading", "")
        match = re.fullmatch(r"第\s*([0-9]+)\s*章", heading)
        if match:
            chapter_page_map[match.group(1)] = max(item["page"] - 1, body_start_page)

    chapters = []
    for item in entries:
        if item["type"] != "chapter":
            continue
        chapter_no = extract_chapter_number(item["title"])
        chapters.append(
            {
                "title": chapter_dir_name(item["title"]),
                "raw_title": item["title"],
                "body_page": chapter_page_map.get(chapter_no, find_page_for_title(page_texts, item["title"], body_start_page)),
                "sections": [],
            }
        )
    chapters.sort(key=lambda item: (item["body_page"], item["title"]))

    cursor = body_start_page
    section_entries = [item for item in entries if item["type"] == "section"]
    section_entries.sort(key=lambda item: (item["page"] if item.get("page") is not None else 10**9, item["title"]))
    for item in section_entries:
        section_page = find_page_for_title(page_texts, item["title"], cursor)
        owner = None
        for chapter in chapters:
            if chapter["body_page"] <= section_page:
                owner = chapter
            else:
                break
        if owner is None:
            continue
        owner["sections"].append(
            {
                "title": section_dir_name(item["title"]),
                "raw_title": item["title"],
                "body_page": section_page,
            }
        )
        cursor = max(cursor, section_page + 1)

    return [chapter for chapter in chapters if chapter["sections"]]


def clean_page_text(text: str) -> str:
    text = text.replace("\u3000", " ").replace("\ufeff", "")
    lines = []
    for raw in text.splitlines():
        line = compact_space(raw)
        if not line:
            lines.append("")
            continue
        if re.fullmatch(r"\d+", line):
            continue
        lines.append(line)
    cleaned = "\n".join(lines)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def chunk_text(text: str, size: int = CHUNK_SIZE) -> list[str]:
    paragraphs = [item.strip() for item in re.split(r"\n{2,}", text) if item.strip()]
    chunks: list[str] = []
    current: list[str] = []
    current_len = 0
    for para in paragraphs:
        extra = len(para) + (2 if current else 0)
        if current and current_len + extra > size:
            chunks.append("\n\n".join(current).strip())
            current = [para]
            current_len = len(para)
        else:
            current.append(para)
            current_len += extra
    if current:
        chunks.append("\n\n".join(current).strip())
    return chunks


def find_page_for_title(page_texts: list[str], title: str, start_index: int = 0) -> int:
    keys = title_keys(title)
    for idx in range(start_index, len(page_texts)):
        top = normalize_text(page_texts[idx][:TITLE_SCAN_WINDOW])
        for key in keys:
            if key and key in top:
                return idx
    # fallback: title body may appear deeper on the page
    for idx in range(start_index, len(page_texts)):
        full = normalize_text(page_texts[idx])
        for key in keys:
            if key and key in full:
                return idx
    return start_index


def build_hierarchy_for_volume(version: str, volume: str, pdf_path: str) -> tuple[int, int]:
    started_at = time.time()
    print(f"[START] {version}/{volume}")
    reader = PdfReader(pdf_path)
    raw_pages = [page.extract_text() or "" for page in reader.pages]
    page_texts = [clean_page_text(text) for text in raw_pages]

    toc_start, toc_end = detect_toc_range(raw_pages)
    toc_entries = parse_toc_entries(version, volume, raw_pages[toc_start:toc_end])
    body_start_page = toc_end
    if version == "粤教版":
        chapters = resolve_yuejiao_structure(volume, toc_entries, page_texts, body_start_page)
    elif version == "鲁科版":
        chapters = resolve_luke_structure(volume, toc_entries, page_texts, body_start_page)
    else:
        chapters = resolve_toc_structure(toc_entries, page_texts, body_start_page)
    if not chapters:
        raise RuntimeError(f"{version}/{volume} 未能从 TOC 解析出章节结构")
    print(f"[TOC] {version}/{volume} chapters={len(chapters)} sections={sum(len(item['sections']) for item in chapters)} pages={len(page_texts)}")

    volume_root = KB_ROOT / version / volume
    legacy_chunk_dir = volume_root / "_source_chunks"
    if legacy_chunk_dir.exists():
        shutil.rmtree(legacy_chunk_dir)
    for stale_dir in [item for item in volume_root.iterdir() if item.is_dir() and not item.name.startswith("_")]:
        shutil.rmtree(stale_dir)

    chapter_dirs: list[str] = []
    section_files: list[str] = []
    section_index: list[dict] = []
    total_chunks = 0
    total_sections = 0

    page_cursor = body_start_page
    for chapter in chapters:
        chapter_page = chapter["body_page"]
        chapter_dir = volume_root / chapter["title"]
        chapter_dir.mkdir(parents=True, exist_ok=True)
        chapter_dirs.append(str(chapter_dir.relative_to(KB_ROOT.parent)).replace("\\", "/"))

        chapter_sections = []
        section_pages: list[int] = []
        section_cursor = chapter_page
        for section in chapter["sections"]:
            section_page = section["body_page"]
            if section_page < section_cursor:
                section_page = find_page_for_title(page_texts, section["raw_title"], section_cursor)
            section_pages.append(section_page)
            section_cursor = section_page + 1

        for idx, section in enumerate(chapter["sections"]):
            start_page = section_pages[idx]
            if idx == 0 and chapter_page < start_page and start_page - chapter_page <= 2:
                start_page = chapter_page
            next_start = section_pages[idx + 1] if idx + 1 < len(section_pages) else None
            if next_start is None:
                next_chapter_page = None
                chapter_idx = chapters.index(chapter)
                if chapter_idx + 1 < len(chapters):
                    next_chapter_page = chapters[chapter_idx + 1]["body_page"]
                end_page = (next_chapter_page - 1) if next_chapter_page is not None and next_chapter_page > start_page else len(page_texts) - 1
            else:
                end_page = next_start - 1

            manual_range = MANUAL_SECTION_PAGE_RANGES.get((version, volume, chapter["title"], section["title"]))
            if manual_range:
                start_page = max(0, manual_range[0] - 1)
                end_page = min(len(page_texts) - 1, manual_range[1] - 1)

            section_dir = chapter_dir / section["title"]
            chunk_dir = section_dir / "_chunks"
            chunk_dir.mkdir(parents=True, exist_ok=True)

            content = "\n\n".join(page_texts[start_page : end_page + 1]).strip()
            content = re.sub(r"\n{3,}", "\n\n", content).strip()
            chunks = chunk_text(content)
            total_chunks += len(chunks)
            total_sections += 1

            preview = chunks[0][:260] if chunks else ""
            section_md = "\n".join(
                [
                    f"# {body_title(section['raw_title']) or section['title']}",
                    "",
                    "## 节点说明",
                    "",
                    f"- 版本：{version}",
                    f"- 册别：{volume}",
                    f"- 章名：{chapter['title']}",
                    f"- 节名：{body_title(section['raw_title']) or section['title']}",
                    f"- PDF 页范围：{start_page + 1}-{end_page + 1}",
                    f"- 文本块数量：{len(chunks)}",
                    "",
                    "## 内容预览",
                    "",
                    preview or "暂无预览内容。",
                ]
            )
            write_text(section_dir / "section.md", section_md)
            section_files.append(str((section_dir / "section.md").relative_to(KB_ROOT.parent)).replace("\\", "/"))

            chunk_meta = []
            for chunk_idx, chunk in enumerate(chunks, start=1):
                chunk_name = f"chunk-{chunk_idx:03d}.md"
                chunk_text_content = "\n".join(
                    [
                        f"# {body_title(section['raw_title']) or section['title']} 文本块 {chunk_idx:03d}",
                        "",
                        f"- 版本：{version}",
                        f"- 册别：{volume}",
                        f"- 章节：{chapter['title']}",
                        f"- 小节：{body_title(section['raw_title']) or section['title']}",
                        "",
                        chunk,
                    ]
                )
                write_text(chunk_dir / chunk_name, chunk_text_content)
                chunk_meta.append(
                    {
                        "name": chunk_name,
                        "path": str((chunk_dir / chunk_name).relative_to(KB_ROOT.parent)).replace("\\", "/"),
                        "chars": len(chunk),
                    }
                )

            chapter_sections.append(
                {
                    "sectionDir": section["title"],
                    "sectionTitle": body_title(section["raw_title"]) or section["title"],
                    "sectionPath": str(section_dir.relative_to(KB_ROOT.parent)).replace("\\", "/"),
                    "chunkCount": len(chunks),
                }
            )
            section_index.append(
                {
                    "chapter": chapter["title"],
                    "section": body_title(section["raw_title"]) or section["title"],
                    "sectionPath": str(section_dir.relative_to(KB_ROOT.parent)).replace("\\", "/"),
                    "chunkCount": len(chunks),
                    "chunks": chunk_meta,
                }
            )

        page_cursor = section_pages[-1] if section_pages else chapter_page
        write_text(
            chapter_dir / "data_structure.md",
            "\n".join(
                [
                    f"# {chapter['title']}",
                    "",
                    "## 小节目录",
                    "",
                    *[f"- {item['sectionTitle']}" for item in chapter_sections],
                ]
            ),
        )
        write_json(chapter_dir / "chapter_index.json", {"chapter": chapter["title"], "sections": chapter_sections})

    catalog_lines = [
        f"# {version} {volume} 目录索引",
        "",
        "## 说明",
        "",
        "- 目录依据：教材 PDF 目录页 + 正文页头自动清洗。",
        "- 目标：统一为 `版本 -> 册别 -> 章 -> 节 -> _chunks` 结构，供 kb-retriever 和本地检索复用。",
        "",
    ]
    for chapter in chapters:
        catalog_lines.append(f"## {chapter['title']}")
        catalog_lines.append("")
        for section in chapter["sections"]:
            catalog_lines.append(f"- {section['title']}")
        catalog_lines.append("")

    data_structure_lines = [
        f"# {version} {volume} 索引",
        "",
        "## 基本信息",
        "",
        f"- 教材版本：{version}",
        f"- 册别：{volume}",
        f"- 章节目录数：{len(chapters)}",
        f"- 小节目录数：{total_sections}",
        f"- 文本块总数：{total_chunks}",
        "",
        "## 目录结构",
        "",
        "- 当前册别已重建为 `章 -> 节 -> _chunks` 三级结构。",
        "- 每个节目录下保留 `section.md` 作为节级入口，`_chunks/` 下保留分块文本。",
        "",
    ]
    for chapter in chapters:
        data_structure_lines.append(f"## {chapter['title']}")
        data_structure_lines.append("")
        for section in chapter["sections"]:
            data_structure_lines.append(f"- {section['title']}")
        data_structure_lines.append("")

    digest_lines = [
        f"# {version} {volume} 文本摘要",
        "",
        "## 处理方式",
        "",
        "- 来源：教材 PDF + pypdf 提取。",
        "- 目录来源：目录页文本与正文页头联合清洗。",
        "- 结构输出：章 -> 节 -> _chunks。",
        "",
        "## 统计",
        "",
        f"- 章节数：{len(chapters)}",
        f"- 小节数：{total_sections}",
        f"- 文本块总数：{total_chunks}",
    ]

    source_headings = []
    catalog_index = {"version": version, "volume": volume, "chapters": []}
    for chapter in chapters:
        source_headings.append({"heading": chapter["title"]})
        catalog_index["chapters"].append(
            {
                "title": chapter["title"],
                "sections": [section["title"] for section in chapter["sections"]],
            }
        )
        for section in chapter["sections"]:
            source_headings.append({"heading": section["title"]})

    volume_index = {
        "version": version,
        "volume": volume,
        "chapterDirs": chapter_dirs,
        "sectionFiles": section_files,
    }

    write_text(volume_root / "catalog.md", "\n".join(catalog_lines))
    write_text(volume_root / "data_structure.md", "\n".join(data_structure_lines))
    write_text(volume_root / "source_digest.md", "\n".join(digest_lines))
    write_json(volume_root / "catalog_index.json", catalog_index)
    write_json(volume_root / "source_headings.json", source_headings)
    write_json(volume_root / "section_index.json", section_index)
    write_json(volume_root / "volume_index.json", volume_index)
    write_json(
        volume_root / "source_pages.json",
        [{"page": idx + 1, "chars": len(text), "preview": text[:200]} for idx, text in enumerate(page_texts)],
    )

    elapsed = time.time() - started_at
    print(
        f"[DONE] {version}/{volume} chapters={len(chapters)} sections={total_sections} chunks={total_chunks} elapsed={elapsed:.1f}s"
    )
    return total_sections, total_chunks


def rebuild_version_data_structure(version: str) -> None:
    version_root = KB_ROOT / version
    volumes = [item for item in version_root.iterdir() if item.is_dir() and not item.name.startswith("_")]
    chapter_count = sum(1 for _ in version_root.glob("*/*/data_structure.md"))
    section_count = sum(1 for _ in version_root.glob("*/*/*/section.md"))
    lines = [
        f"# {version} 教材索引",
        "",
        "## 基本信息",
        "",
        f"- 教材版本：{version}",
        f"- 已挂载册别数：{len(volumes)}",
        f"- 章节目录数：{chapter_count}",
        f"- 小节文档数：{section_count}",
        "",
        "## 册别目录",
        "",
    ]
    index_payload = {"version": version, "volumes": []}
    for volume in sorted(volumes, key=lambda item: item.name):
        section_docs = sum(1 for _ in volume.glob("*/*/section.md"))
        lines.append(f"- {volume.name}：{section_docs} 个节级文档")
        index_payload["volumes"].append({"volume": volume.name, "sectionDocs": section_docs})
    write_text(version_root / "data_structure.md", "\n".join(lines))
    write_json(version_root / "version_index.json", index_payload)


def rebuild_root_data_structure() -> None:
    lines = [
        "# 教材知识库索引",
        "",
        "## 用途",
        "",
        "- 面向教师端教材版本选择、知识点检索、剧情生成和问答支撑。",
        "- 当前目录按 `kb-retriever` 的索引方式组织为“版本 -> 册别 -> 章节 -> 小节 -> _chunks”。",
        "- 每一级目录都补充 `data_structure.md`，便于逐层缩小范围定位知识片段。",
        "",
        "## 已整理版本",
        "",
    ]
    for version in TARGET_VERSIONS + ["教科版"]:
        version_root = KB_ROOT / version
        if not version_root.exists():
            continue
        section_docs = sum(1 for _ in version_root.glob("*/*/*/section.md"))
        lines.append(f"- `{version}/`：当前节级文档数 {section_docs}。")
    write_text(KB_ROOT / "data_structure.md", "\n".join(lines))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="重建教材知识库的标准层级结构")
    parser.add_argument("--version", action="append", dest="versions", help="仅处理指定教材版本，可重复传入")
    parser.add_argument("--volume", action="append", dest="volumes", help="仅处理指定册别，可重复传入")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    manifest_map = {(item["version"], item["volume"]): item["pdf"] for item in manifest}

    target_versions = args.versions or TARGET_VERSIONS

    for version in target_versions:
        version_root = KB_ROOT / version
        if not version_root.exists():
            raise RuntimeError(f"知识库中缺少版本目录：{version_root}")
        for volume_dir in sorted(item for item in version_root.iterdir() if item.is_dir() and not item.name.startswith("_")):
            if args.volumes and volume_dir.name not in args.volumes:
                continue
            key = (version, volume_dir.name)
            pdf_path = manifest_map.get(key)
            if not pdf_path:
                raise RuntimeError(f"manifest 中缺少 {version}/{volume_dir.name} 的 PDF 映射")
            build_hierarchy_for_volume(version, volume_dir.name, pdf_path)
        rebuild_version_data_structure(version)

    rebuild_root_data_structure()


if __name__ == "__main__":
    main()
