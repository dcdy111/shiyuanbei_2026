from __future__ import annotations

import json
import re
import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
KB_ROOT = ROOT / "knowledge" / "textbooks" / "教科版"
PROCESSED_ROOT = ROOT / "knowledge" / "processed" / "pdf_text" / "textbooks" / "教科版"

INDEX_FILE_NAMES = {
    "catalog.md",
    "data_structure.md",
    "source_digest.md",
    "section.md",
}


MANUAL_TOC = {
    "选择性必修二": {
        "chapter_anchor": "磁场对电流的作用",
        "chapters": [
            {
                "title": "第一章-磁场对电流的作用",
                "anchor": "磁场对电流的作用",
                "sections": [
                    {"title": "1-安培力", "anchors": ["我们已经知道，通电导线在磁场中受到磁场力作用", "安培力"]},
                    {"title": "2-安培力的应用", "anchors": ["安培力的发现不仅进一步指出了电与磁的相互联系", "安培力的应用"]},
                    {"title": "3-洛伦兹力", "anchors": ["运动电荷在磁场中受到的磁场力，称为洛伦兹力", "洛伦兹力（Lorentz force"]},
                    {"title": "4-洛伦兹力的应用", "anchors": ["洛伦兹力的应用\n 一个带电粒子在洛伦兹力作用下做匀速圆周运动", "洛伦兹力的应用"]},
                ],
            },
            {
                "title": "第二章-电磁感应及其应用",
                "anchor": "电磁感应及其应用",
                "sections": [
                    {"title": "1-楞次定律", "anchors": ["我们已经知道，只要穿过闭合导体回路的磁通量发生变化", "楞次定律"]},
                    {"title": "2-法拉第电磁感应定律", "anchors": ["法拉第电磁感应定律"]},
                    {
                        "title": "3-涡流、电磁阻尼和电磁驱动",
                        "anchors": ["涡流电磁阻尼电磁驱动", "涡流（eddy current）", "由于电磁感应，在大块金属中会形成感应电流"],
                    },
                    {"title": "4-自感", "anchors": ["自感（self-induction）", "自感"]},
                ],
            },
            {
                "title": "第三章-交流电",
                "anchor": "交变电流的产生与描述",
                "sections": [
                    {"title": "1-交变电流", "anchors": ["我们家庭里的电视机、空调、电冰箱、洗衣机、微波炉、电热水器等用电器使用的都是交变电流", "交变电流"]},
                    {"title": "2-正弦交变电流的描述", "anchors": ["正弦交变电流的描述"]},
                    {"title": "3-变压器", "anchors": [" 变压器\n", "变压器"]},
                    {"title": "4-电能的传输", "anchors": ["“西电东送”是“西部大开发”的重点工程", "电能的传输"]},
                ],
            },
            {
                "title": "第四章-电磁振荡与电磁波",
                "anchor": "电磁振荡",
                "sections": [
                    {"title": "1-电磁振荡", "anchors": ["LC振荡电路中的振荡电流是怎样产生的呢", "电磁振荡"]},
                    {"title": "2-电磁波", "anchors": ["电磁波\n 通过上一节的学习，我们知道振荡电路中的能量有一部分要转化成内能", "麦克斯韦研究了电现象和磁现象的区别和联系"]},
                    {"title": "3-电磁波谱", "anchors": ["电磁波的波长和频率有一个很宽的范围", "电磁波谱"]},
                    {"title": "4-无线电波的发射、传播与接收", "anchors": ["无线电波的发射、 传播与接收", "无线电波的发射、传播与接收"]},
                    {"title": "5-无线电波与移动互联网", "anchors": ["无线电波与移动互联网", "今天，人类迈人移动互联时代"]},
                ],
            },
            {
                "title": "第五章-传感器",
                "anchor": "主题一传感器及其原理",
                "sections": [
                    {"title": "1-认识传感器", "anchors": ["其实，它们都离不开一种探测装置一传感器", "认识传感器"]},
                    {"title": "2-常见传感器的工作原理", "anchors": ["那么，传感器是如何把采集到的信息转换为电信号的呢", "常见传感器的工作原理"]},
                    {"title": "3-传感器的应用举例", "anchors": ["传感器的应用极其广泛", "传感器的应用举例"]},
                    {"title": "4-自制简单的控制电路", "anchors": ["自制简单的控制电路"]},
                ],
            },
        ],
    },
    "选择性必修三": {
        "chapter_anchor": "分子动理论",
        "chapters": [
            {
                "title": "第一章-分子动理论",
                "anchor": "分子动理论",
                "sections": [
                    {"title": "1-物体是由大量分子组成的", "anchors": ["物体是由大量分子组成的"]},
                    {"title": "2-实验：用油膜法估测油酸分子的大小", "anchors": ["实验：用油膜法估测油酸分子的大小"]},
                    {"title": "3-分子的热运动", "anchors": ["分子的热运动"]},
                    {"title": "4-分子间的相互作用", "anchors": ["分子间的相互作用"]},
                    {"title": "5-分子热运动的统计规律", "anchors": ["分子热运动的统计规律"]},
                ],
            },
            {
                "title": "第二章-固体、液体和气体",
                "anchor": "固体、 液体和气体",
                "sections": [
                    {"title": "1-固体和固体材料", "anchors": ["固体和固体材料"]},
                    {"title": "2-液体", "anchors": ["。液体", "\n液体\n", "液体"]},
                    {"title": "3-温度和温标", "anchors": ["温度和温标"]},
                    {"title": "4-实验：探究气体等温变化的规律", "anchors": ["实验：探究气体等温变化的规律", "一实验：探究气体等温变化的规律"]},
                    {"title": "5-气体的等容变化和等压变化", "anchors": ["气体的等容变化和等压变化"]},
                ],
            },
            {
                "title": "第三章-热力学定律",
                "anchor": "热力学定律",
                "sections": [
                    {"title": "1-热力学第一定律", "anchors": ["热力学第一定律"]},
                    {"title": "2-能量守恒定律", "anchors": ["能量守恒定律"]},
                    {"title": "3-热力学第二定律", "anchors": ["热力学第二定律"]},
                ],
            },
            {
                "title": "第四章-原子",
                "anchor": "电子的发现",
                "sections": [
                    {"title": "1-电子的发现", "anchors": ["从德谟克利特（约前460一前370）提出原子的猜想和假说", "电子的发现"]},
                    {"title": "2-原子的核式结构模型", "anchors": ["电子的发现使人们认识到原子不是组成物质的最小微粒", "原子的核式结构模型"]},
                    {"title": "3-光谱和原子光谱", "anchors": ["物体发出的光，通常不是单色光", "光谱原子光谱"]},
                    {"title": "4-玻尔的原子模型与能级", "anchors": ["玻尔把原子的核式结构模型、原子光谱和普朗克量子概念结合起来", "玻尔的原子模型能级"]},
                ],
            },
            {
                "title": "第五章-原子核与基本粒子",
                "anchor": "原子核与基本粒子",
                "sections": [
                    {"title": "1-原子核的组成", "anchors": ["玻尔的原子模型建立后，科学家接着就思索这样的问题：原子核还能不能再分", "原子核的组成"]},
                    {"title": "2-放射性元素的衰变", "anchors": ["放射性元素是不稳定的，会自发地蜕变为另一种元素", "放射性元素的衰变"]},
                    {"title": "3-核反应与结合能", "anchors": ["用仪粒子、质子、中子、光子或高能电子去轰击一些原子核", "核反应结合能"]},
                    {"title": "4-核裂变与核聚变", "anchors": ["一核裂变核聚变", "把轻原子核聚合成较重原子核的反应称为聚变反应"]},
                    {"title": "5-粒子物理学发展概况", "anchors": ["粒子物理学发展概况"]},
                ],
            },
            {
                "title": "第六章-波粒二象性",
                "anchor": "波粒二象性",
                "sections": [
                    {"title": "1-量子论初步", "anchors": ["量子论初步"]},
                    {"title": "2-光电效应", "anchors": ["光电效应"]},
                    {"title": "3-波粒二象性", "anchors": ["波粒二象性"]},
                ],
            },
        ],
    },
}


def normalize_title(title: str) -> str:
    return re.sub(r"^[0-9]+-", "", title)


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content.strip() + "\n", encoding="utf-8")


def write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def normalize_for_match(value: str) -> str:
    return re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]+", "", value or "")


def build_compact_mapping(text: str) -> tuple[str, list[int]]:
    compact_chars: list[str] = []
    mapping: list[int] = []
    for idx, char in enumerate(text):
        if re.match(r"[0-9A-Za-z\u4e00-\u9fff]", char):
            compact_chars.append(char)
            mapping.append(idx)
    return "".join(compact_chars), mapping


def find_after(text: str, anchors: list[str], start: int, compact_text: str, compact_mapping: list[int]) -> int:
    for anchor in anchors:
        pos = text.find(anchor, start)
        if pos >= 0:
            return pos
        anchor_compact = normalize_for_match(anchor)
        if not anchor_compact:
            continue
        start_compact = 0
        while start_compact < len(compact_mapping) and compact_mapping[start_compact] < start:
            start_compact += 1
        compact_pos = compact_text.find(anchor_compact, start_compact)
        if compact_pos >= 0:
            return compact_mapping[compact_pos]
    return -1


def clean_section_text(text: str) -> str:
    text = text.replace("\u3000", " ")
    text = re.sub(r"\r\n?", "\n", text)
    text = re.sub(r"[ \t]+", " ", text)
    lines = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            lines.append("")
            continue
        if re.fullmatch(r"[oO0·•令]+", line):
            continue
        lines.append(line)
    text = "\n".join(lines)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def chunk_section_text(text: str, max_chars: int = 1200) -> list[str]:
    paragraphs = [item.strip() for item in re.split(r"\n{2,}", text) if item.strip()]
    chunks: list[str] = []
    current: list[str] = []
    current_len = 0
    for para in paragraphs:
        para_len = len(para)
        if current and current_len + para_len + 2 > max_chars:
            chunks.append("\n\n".join(current).strip())
            current = [para]
            current_len = para_len
            continue
        current.append(para)
        current_len += para_len + (2 if current_len else 0)
    if current:
        chunks.append("\n\n".join(current).strip())
    return chunks


def build_section_ranges(text: str, volume_cfg: dict) -> list[dict]:
    ranges: list[dict] = []
    compact_text, compact_mapping = build_compact_mapping(text)
    cursor = 0
    for chapter in volume_cfg["chapters"]:
        chapter_start = find_after(text, [chapter["anchor"]], cursor, compact_text, compact_mapping)
        if chapter_start >= 0:
            cursor = chapter_start
        for section in chapter["sections"]:
            pos = find_after(text, section["anchors"], cursor, compact_text, compact_mapping)
            if pos < 0:
                raise RuntimeError(f"未找到锚点：{section['title']}")
            ranges.append(
                {
                    "chapter": chapter["title"],
                    "section": section["title"],
                    "sectionTitle": normalize_title(section["title"]),
                    "start": pos,
                }
            )
            cursor = pos + 1
    for idx, item in enumerate(ranges):
        item["end"] = ranges[idx + 1]["start"] if idx + 1 < len(ranges) else len(text)
    return ranges


def build_catalog_markdown(volume: str, chapters: list[dict]) -> str:
    lines = [f"# 教科版 {volume} 目录索引", "", "## 说明", "", "- 目录依据：Word 转换文本 + 人工校正。", "- 目标：统一章名与节名，供后续 RAG 检索、分块和前端目录展示复用。", ""]
    for chapter in chapters:
        lines.append(f"## {chapter['title']}")
        lines.append("")
        for section in chapter["sections"]:
            lines.append(f"- {section['title']}")
        lines.append("")
    return "\n".join(lines).strip()


def build_volume_data_structure(volume: str, chapters: list[dict], section_count: int) -> str:
    lines = [
        f"# 教科版 {volume} 索引",
        "",
        "## 基本信息",
        "",
        "- 教材版本：教科版",
        f"- 册别：{volume}",
        "- 出版社：教育科学出版社",
        f"- 章节目录数：{len(chapters)}",
        f"- 小节目录数：{section_count}",
        "",
        "## 目录结构",
        "",
        "- 当前册别已按“章 -> 节 -> chunk”三级结构重建。",
        "- 每个小节目录下保留 `section.md` 作为节级入口，`_chunks/` 下保留可检索文本块。",
        "",
    ]
    for chapter in chapters:
        lines.append(f"## {chapter['title']}")
        lines.append("")
        for section in chapter["sections"]:
            lines.append(f"- {section['title']}")
        lines.append("")
    return "\n".join(lines).strip()


def rebuild_volume(volume: str, volume_cfg: dict) -> None:
    volume_root = KB_ROOT / volume
    processed_path = PROCESSED_ROOT / volume / "word_text.txt"
    text = clean_section_text(processed_path.read_text(encoding="utf-8"))
    section_ranges = build_section_ranges(text, volume_cfg)

    legacy_chunk_dir = volume_root / "_source_chunks"
    if legacy_chunk_dir.exists():
        shutil.rmtree(legacy_chunk_dir)

    chapter_dirs: list[str] = []
    section_files: list[str] = []
    section_index: list[dict] = []

    for chapter in volume_cfg["chapters"]:
        chapter_dir = volume_root / chapter["title"]
        if chapter_dir.exists():
            shutil.rmtree(chapter_dir)
        chapter_dir.mkdir(parents=True, exist_ok=True)
        chapter_dirs.append(str(chapter_dir.relative_to(KB_ROOT.parent)).replace("\\", "/"))

        chapter_sections = [item for item in section_ranges if item["chapter"] == chapter["title"]]
        chapter_data = []
        for section_order, section in enumerate(chapter_sections, start=1):
            section_dir = chapter_dir / section["section"]
            chunk_dir = section_dir / "_chunks"
            chunk_dir.mkdir(parents=True, exist_ok=True)

            content = clean_section_text(text[section["start"] : section["end"]])
            chunks = chunk_section_text(content)
            preview = chunks[0][:240] if chunks else ""
            section_md = "\n".join(
                [
                    f"# {section['sectionTitle']}",
                    "",
                    "## 节点说明",
                    "",
                    f"- 章名：{chapter['title']}",
                    f"- 节名：{section['sectionTitle']}",
                    f"- 文本块数量：{len(chunks)}",
                    "- 来源：Word 转换文本，已按节级锚点切分。",
                    "",
                    "## 内容预览",
                    "",
                    preview or "暂无预览内容。",
                ]
            )
            write_text(section_dir / "section.md", section_md)
            section_files.append(str((section_dir / "section.md").relative_to(KB_ROOT.parent)).replace("\\", "/"))

            chunk_index = []
            for idx, chunk in enumerate(chunks, start=1):
                chunk_name = f"chunk-{idx:03d}.md"
                chunk_text = "\n".join(
                    [
                        f"# {section['sectionTitle']} 文本块 {idx:03d}",
                        "",
                        f"- 教材：教科版 {volume}",
                        f"- 章节：{chapter['title']}",
                        f"- 小节：{section['sectionTitle']}",
                        "",
                        chunk,
                    ]
                )
                write_text(chunk_dir / chunk_name, chunk_text)
                chunk_index.append(
                    {
                        "name": chunk_name,
                        "path": str((chunk_dir / chunk_name).relative_to(KB_ROOT.parent)).replace("\\", "/"),
                        "chars": len(chunk),
                    }
                )

            chapter_data.append(
                {
                    "order": section_order,
                    "sectionDir": section["section"],
                    "sectionTitle": section["sectionTitle"],
                    "sectionPath": str(section_dir.relative_to(KB_ROOT.parent)).replace("\\", "/"),
                    "chunkCount": len(chunks),
                }
            )
            section_index.append(
                {
                    "chapter": chapter["title"],
                    "section": section["sectionTitle"],
                    "sectionPath": str(section_dir.relative_to(KB_ROOT.parent)).replace("\\", "/"),
                    "chunkCount": len(chunks),
                    "chunks": chunk_index,
                }
            )

        write_text(
            chapter_dir / "data_structure.md",
            "\n".join(
                [
                    f"# {chapter['title']}",
                    "",
                    "## 小节目录",
                    "",
                    *[f"- {item['sectionTitle']}" for item in chapter_data],
                ]
            ),
        )
        write_json(chapter_dir / "chapter_index.json", {"chapter": chapter["title"], "sections": chapter_data})

    manual_catalog = build_catalog_markdown(volume, volume_cfg["chapters"])
    digest_lines = [
        f"# 教科版 {volume} 文本摘要",
        "",
        "## 处理方式",
        "",
        "- 文本来源：本机 Word 转换出的 `word_text.txt`。",
        "- 目录处理：对目录页识别结果进行人工校正。",
        "- 分块结构：按“章 -> 节 -> chunk”三级结构重建。",
        "",
        "## 统计",
        "",
        f"- 章节数：{len(volume_cfg['chapters'])}",
        f"- 小节数：{len(section_index)}",
        f"- 文本块总数：{sum(item['chunkCount'] for item in section_index)}",
        "",
        "## 人工校正目录",
        "",
    ]
    for chapter in volume_cfg["chapters"]:
        digest_lines.append(f"- {chapter['title']}")
        for section in chapter["sections"]:
            digest_lines.append(f"  - {section['title']}")

    source_headings = []
    for chapter in volume_cfg["chapters"]:
        source_headings.append({"heading": chapter["title"]})
        for section in chapter["sections"]:
            source_headings.append({"heading": section["title"]})

    catalog_index = {
        "version": "教科版",
        "volume": volume,
        "mode": "manual_corrected",
        "chapters": [
            {
                "title": chapter["title"],
                "sections": [section["title"] for section in chapter["sections"]],
            }
            for chapter in volume_cfg["chapters"]
        ],
    }
    volume_index = {
        "version": "教科版",
        "volume": volume,
        "chapterDirs": chapter_dirs,
        "sectionFiles": section_files,
    }

    write_text(volume_root / "catalog.md", manual_catalog)
    write_text(volume_root / "source_digest.md", "\n".join(digest_lines))
    write_text(volume_root / "data_structure.md", build_volume_data_structure(volume, volume_cfg["chapters"], len(section_index)))
    write_json(volume_root / "catalog_index.json", catalog_index)
    write_json(volume_root / "source_headings.json", source_headings)
    write_json(volume_root / "section_index.json", section_index)
    write_json(volume_root / "volume_index.json", volume_index)


def main() -> None:
    for volume, cfg in MANUAL_TOC.items():
        rebuild_volume(volume, cfg)


if __name__ == "__main__":
    main()
