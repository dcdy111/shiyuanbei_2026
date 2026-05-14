from __future__ import annotations

import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
KB_DIR = ROOT / "knowledge" / "textbooks"
SOURCE_ROOT = ROOT / "materials" / "textbooks"


VERSION_SOURCE_MAP = {
    "人教版": {
        "source_dir": "人教版-人民教育出版社",
        "publisher": "人民教育出版社",
        "coverage_focus": "万有引力与宇宙航行",
        "retrieval_tags": ["高中物理", "航天", "万有引力", "宇宙航行", "科学史"],
    },
    "教科版": {
        "source_dir": "教科版-教育科学出版社",
        "publisher": "教育科学出版社",
        "coverage_focus": "万有引力与航天",
        "retrieval_tags": ["高中物理", "航天", "万有引力", "宇宙航行", "科学探究"],
    },
    "沪科技版": {
        "source_dir": "沪科技版-上海科学技术出版社",
        "publisher": "上海科学技术出版社",
        "coverage_focus": "高中物理全册公开教材源",
        "retrieval_tags": ["高中物理", "教材原文", "必修", "选择性必修", "上海科学技术出版社"],
    },
    "沪科教版": {
        "source_dir": "沪科教版-上海科技教育出版社",
        "publisher": "上海科技教育出版社",
        "coverage_focus": "高中物理全册公开教材源",
        "retrieval_tags": ["高中物理", "教材原文", "必修", "选择性必修", "上海科技教育出版社"],
    },
    "粤教版": {
        "source_dir": "粤教版-广东教育出版社",
        "publisher": "广东教育出版社",
        "coverage_focus": "万有引力与航天",
        "retrieval_tags": ["高中物理", "航天", "万有引力", "宇宙航行", "科学方法"],
    },
    "鲁科版": {
        "source_dir": "鲁科版-山东科学技术出版社",
        "publisher": "山东科学技术出版社",
        "coverage_focus": "万有引力定律及航天",
        "retrieval_tags": ["高中物理", "航天", "万有引力", "宇宙航行", "时代价值"],
    },
}

LEGACY_ALIAS_MAP = {
    "沪教版": {"merged_to": "沪科技版", "note": "旧人工整理目录已并入沪科技版，避免与公开教材源版本重复。"},
    "鲁教版": {"merged_to": "鲁科版", "note": "旧人工整理目录已并入鲁科版，避免与公开教材源版本重复。"},
}


CN_NUM = {"一": 1, "二": 2, "三": 3}


def volume_sort_key(name: str) -> tuple[int, int]:
    if name.startswith("必修"):
        prefix = 1
        tail = name[len("必修") :]
    elif name.startswith("选择性必修"):
        prefix = 2
        tail = name[len("选择性必修") :]
    else:
        prefix = 9
        tail = name
    return prefix, CN_NUM.get(tail[-1], 99)


def parse_volume_from_filename(filename: str) -> str | None:
    match = re.search(r"物理(必修|选择性必修)\s*第([一二三])册", filename)
    if not match:
        return None
    series, number = match.groups()
    return f"{series}{number}"


def chapter_sort_key(name: str) -> tuple[int, str]:
    match = re.match(r"第([一二三四五六七八九十0-9]+)章", name)
    if match:
        token = match.group(1)
        if token.isdigit():
            return int(token), name
    return 999, name


def section_sort_key(name: str) -> tuple[int, str]:
    match = re.match(r"第([0-9]+)节", name)
    if match:
        return int(match.group(1)), name
    if name.startswith("导言"):
        return 0, name
    if name.startswith("拓展"):
        return 998, name
    return 999, name


def scan_source_volumes(source_dir_name: str | None) -> list[dict]:
    if not source_dir_name:
        return []
    source_dir = SOURCE_ROOT / source_dir_name
    if not source_dir.exists():
        return []

    volumes = []
    for path in sorted(source_dir.glob("*.pdf")):
        volume_name = parse_volume_from_filename(path.name)
        if not volume_name:
            continue
        volumes.append(
            {
                "volume": volume_name,
                "sourceFileName": path.name,
                "sourcePath": str(path),
            }
        )
    return sorted(volumes, key=lambda item: volume_sort_key(item["volume"]))


def scan_sections(version_dir: Path) -> list[dict]:
    sections = []
    for md_path in sorted(version_dir.rglob("*.md")):
        if md_path.name == "data_structure.md":
            continue
        relative = md_path.relative_to(version_dir)
        if any(part.startswith("_") for part in relative.parts):
            continue
        parts = relative.parts
        if len(parts) < 3:
            continue
        volume = parts[0]
        chapter = parts[1]
        sections.append(
            {
                "path": str(relative).replace("\\", "/"),
                "volume": volume,
                "chapter": chapter,
                "sectionFile": md_path.name,
                "sectionTitle": md_path.stem,
            }
        )
    return sections


def is_direct_section_markdown(path: Path, base_dir: Path) -> bool:
    relative = path.relative_to(base_dir)
    if path.name == "data_structure.md":
        return False
    if any(part.startswith("_") for part in relative.parts):
        return False
    if path.name in {"source_digest.md", "catalog.md"}:
        return False
    return len(relative.parts) >= 3


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content.strip() + "\n", encoding="utf-8")


def write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def build_root_data_structure(version_records: list[dict]) -> str:
    lines = [
        "# 教材知识库索引",
        "",
        "## 用途",
        "",
        "- 面向教师端教材版本选择、知识点检索、剧情生成和问答支撑。",
        "- 当前目录严格按 `kb-retriever` 约定组织为“版本 -> 册别 -> 章节 -> 小节 Markdown”。",
        "- 每一级目录都补充 `data_structure.md`，供 Agent 先读索引、再缩小范围、再定位具体片段。",
        "",
        "## 当前组织原则",
        "",
        "1. 教材正文知识仍以各小节 Markdown 为主，保证本地文本可直接召回。",
        "2. 公开教材 PDF 作为源材料登记在版本与册别索引中，便于后续继续扩充正文抽取。",
        "3. 机器可读索引统一写入 `_meta/` 与各层级 `*_index.json`，方便后续接入批处理或向量化流程。",
        "",
        "## 已整理版本",
        "",
    ]
    for record in version_records:
        lines.append(
            f"- `{record['version']}/`：{record['publisher']}，"
            f"已挂载 {record['sourceVolumeCount']} 个册别源文件，"
            f"现有 {record['sectionCount']} 个可检索 Markdown 文档。"
        )
    lines.extend(
        [
            "",
            "## 辅助索引",
            "",
            "- `source_index.md`：教材源文件总览与映射关系。",
            "- `_meta/version_registry.json`：版本级机器可读清单。",
            "- `_meta/source_manifest.json`：公开 PDF 文件来源清单。",
        ]
    )
    return "\n".join(lines)


def build_source_index(version_records: list[dict]) -> str:
    lines = [
        "# 教材来源索引",
        "",
        "## 说明",
        "",
        "- 当前教材知识库同时保留两套来源：",
        "  - 已整理好的小节 Markdown，用于直接检索。",
        "  - 已下载的公开教材 PDF，用于后续继续扩充册别与章节正文。",
        "- 本文件只做来源登记与版本映射，不承担具体知识片段检索。",
        "",
        "## 版本映射",
        "",
    ]
    for record in version_records:
        lines.append(f"### {record['version']}")
        lines.append("")
        lines.append(f"- 出版社：{record['publisher']}")
        lines.append(f"- 当前聚焦主题：{record['coverageFocus']}")
        lines.append(f"- 当前可检索 Markdown 数量：{record['sectionCount']}")
        if record["sourceDir"]:
            lines.append(f"- 源目录：`materials/textbooks/{record['sourceDir']}`")
        else:
            lines.append("- 源目录：当前未映射到已下载公开 PDF，先保留本地整理结果。")
        if record["sourceVolumes"]:
            lines.append("- 已挂载册别：")
            for volume in record["sourceVolumes"]:
                lines.append(f"  - `{volume['volume']}` -> `{volume['sourceFileName']}`")
        else:
            lines.append("- 已挂载册别：待补")
        lines.append("")
    return "\n".join(lines)


def build_meta_data_structure() -> str:
    return "\n".join(
        [
            "# 教材知识库元数据索引",
            "",
            "## 用途",
            "",
            "- 保存教材知识库的机器可读清单，不直接作为课堂检索正文。",
            "- 供后续批处理脚本、RAG 建库脚本和目录巡检使用。",
            "",
            "## 文件说明",
            "",
            "- `version_registry.json`：版本、册别、章节、小节覆盖统计。",
            "- `source_manifest.json`：公开教材 PDF 来源映射。",
            "- `textbook_stats.json`：版本级计数摘要。",
            "- `legacy_aliases.json`：旧目录别名与合并去向。",
        ]
    )


def build_alias_data_structure() -> str:
    lines = [
        "# 旧目录合并说明",
        "",
        "## 用途",
        "",
        "- 保存历史人工整理目录，避免与当前主教材版本形成重复入口。",
        "- 当前主入口只保留已统一后的版本名，旧目录不再作为前端教材版本展示。",
        "",
        "## 合并关系",
        "",
    ]
    for alias, meta in LEGACY_ALIAS_MAP.items():
        lines.append(f"- `{alias}` -> `{meta['merged_to']}`：{meta['note']}")
    return "\n".join(lines)


def build_version_data_structure(record: dict) -> str:
    lines = [
        f"# {record['version']} 教材索引",
        "",
        "## 基本信息",
        "",
        f"- 教材版本：{record['version']}",
        f"- 出版社：{record['publisher']}",
        f"- 当前聚焦主题：{record['coverageFocus']}",
        f"- 当前可检索 Markdown 数量：{record['sectionCount']}",
        f"- 检索标签：{'、'.join(record['retrievalTags'])}",
        "",
        "## 册别结构",
        "",
    ]
    for volume in record["volumes"]:
        lines.append(
            f"- `{volume['volume']}/`："
            f"{'已挂载公开 PDF' if volume['sourcePath'] else '暂无公开 PDF 映射'}，"
            f"当前含 {len(volume['chapterDirs'])} 个章节目录、{len(volume['sectionFiles'])} 个小节文件。"
        )
    lines.extend(
        [
            "",
            "## 检索建议",
            "",
            "1. 先读取本目录 `data_structure.md` 判断使用哪个册别。",
            "2. 再进入对应册别目录读取其 `data_structure.md`，缩小到章节。",
            "3. 最后在具体小节 Markdown 中抽取正文片段。",
        ]
    )
    return "\n".join(lines)


def build_volume_data_structure(version_name: str, volume: dict, record: dict) -> str:
    lines = [
        f"# {version_name} {volume['volume']} 索引",
        "",
        "## 基本信息",
        "",
        f"- 教材版本：{version_name}",
        f"- 册别：{volume['volume']}",
        f"- 出版社：{record['publisher']}",
        f"- 源 PDF：{volume['sourceFileName'] if volume['sourceFileName'] else '待补'}",
        f"- 章节目录数：{len(volume['chapterDirs'])}",
        f"- 小节文件数：{len(volume['sectionFiles'])}",
        "",
        "## 章节目录",
        "",
    ]
    if volume["chapterDirs"]:
        for chapter in volume["chapterDirs"]:
            lines.append(f"- `{chapter}/`")
    else:
        lines.append("- 当前册别仅完成源文件挂载，正文章节待继续抽取。")
    lines.extend(
        [
            "",
            "## 维护说明",
            "",
            "- 本层用于把公开教材 PDF 和已抽取章节绑定起来。",
            "- 后续若新增章节正文，请继续放在本册别下对应章节目录中。",
        ]
    )
    return "\n".join(lines)


def build_chapter_data_structure(version_name: str, volume_name: str, chapter_name: str, section_files: list[str]) -> str:
    lines = [
        f"# {chapter_name} 索引",
        "",
        "## 基本信息",
        "",
        f"- 教材版本：{version_name}",
        f"- 册别：{volume_name}",
        f"- 章节：{chapter_name}",
        f"- 小节数量：{len(section_files)}",
        "",
        "## 小节列表",
        "",
    ]
    for name in section_files:
        lines.append(f"- `{name}`")
    lines.extend(
        [
            "",
            "## 检索建议",
            "",
            "- 需要高召回时，优先用章节名 + 小节名 + 关键词联合检索。",
            "- 需要精确作答时，直接进入对应小节 Markdown 的“教材内容摘录”部分。",
        ]
    )
    return "\n".join(lines)


def main() -> None:
    for version_name in VERSION_SOURCE_MAP:
        (KB_DIR / version_name).mkdir(parents=True, exist_ok=True)

    version_dirs = sorted([KB_DIR / name for name in VERSION_SOURCE_MAP.keys()], key=lambda item: item.name)
    meta_dir = KB_DIR / "_meta"
    meta_dir.mkdir(parents=True, exist_ok=True)

    version_records = []
    source_manifest = []

    for version_dir in version_dirs:
        version_name = version_dir.name
        meta = VERSION_SOURCE_MAP[version_name]
        sections = scan_sections(version_dir)
        source_volumes = scan_source_volumes(meta["source_dir"])
        source_by_volume = {item["volume"]: item for item in source_volumes}

        existing_volumes = {path.name for path in version_dir.iterdir() if path.is_dir()}
        volume_names = sorted(existing_volumes | set(source_by_volume.keys()), key=volume_sort_key)

        volumes = []
        for volume_name in volume_names:
            volume_dir = version_dir / volume_name
            volume_dir.mkdir(parents=True, exist_ok=True)

            chapter_dirs = sorted(
                [path.name for path in volume_dir.iterdir() if path.is_dir() and not path.name.startswith("_")],
                key=chapter_sort_key,
            )
            section_files = sorted(
                [path.name for path in volume_dir.rglob("*.md") if is_direct_section_markdown(path, volume_dir)],
                key=section_sort_key,
            )

            source_info = source_by_volume.get(volume_name, {})
            volume_record = {
                "volume": volume_name,
                "sourceFileName": source_info.get("sourceFileName", ""),
                "sourcePath": source_info.get("sourcePath", ""),
                "chapterDirs": chapter_dirs,
                "sectionFiles": section_files,
            }
            volumes.append(volume_record)

            write_text(volume_dir / "data_structure.md", build_volume_data_structure(version_name, volume_record, meta))
            write_json(
                volume_dir / "volume_index.json",
                {
                    "version": version_name,
                    "volume": volume_name,
                    "sourceFileName": volume_record["sourceFileName"],
                    "sourcePath": volume_record["sourcePath"],
                    "chapterDirs": chapter_dirs,
                    "sectionFiles": section_files,
                },
            )

            for chapter_name in chapter_dirs:
                chapter_dir = volume_dir / chapter_name
                chapter_sections = sorted(
                    [path.name for path in chapter_dir.glob("*.md") if path.name not in {"data_structure.md", "catalog.md", "source_digest.md"}],
                    key=section_sort_key,
                )
                write_text(
                    chapter_dir / "data_structure.md",
                    build_chapter_data_structure(version_name, volume_name, chapter_name, chapter_sections),
                )
                write_json(
                    chapter_dir / "section_index.json",
                    {
                        "version": version_name,
                        "volume": volume_name,
                        "chapter": chapter_name,
                        "sections": chapter_sections,
                    },
                )

        section_count = len(sections)
        record = {
            "version": version_name,
            "publisher": meta["publisher"],
            "coverageFocus": meta["coverage_focus"],
            "sourceDir": meta["source_dir"],
            "sourceVolumes": source_volumes,
            "sourceVolumeCount": len(source_volumes),
            "sectionCount": section_count,
            "retrievalTags": meta["retrieval_tags"],
            "volumes": volumes,
        }
        version_records.append(record)
        source_manifest.append(
            {
                "version": version_name,
                "sourceDir": meta["source_dir"],
                "publisher": meta["publisher"],
                "sourceVolumes": source_volumes,
            }
        )

        write_text(version_dir / "data_structure.md", build_version_data_structure(record))
        write_json(
            version_dir / "version_index.json",
            {
                "version": version_name,
                "publisher": meta["publisher"],
                "coverageFocus": meta["coverage_focus"],
                "retrievalTags": meta["retrieval_tags"],
                "volumes": volumes,
                "sectionCount": section_count,
            },
        )

    write_text(KB_DIR / "data_structure.md", build_root_data_structure(version_records))
    write_text(KB_DIR / "source_index.md", build_source_index(version_records))
    write_text(meta_dir / "data_structure.md", build_meta_data_structure())
    write_json(meta_dir / "version_registry.json", version_records)
    write_json(meta_dir / "source_manifest.json", source_manifest)
    write_json(meta_dir / "legacy_aliases.json", LEGACY_ALIAS_MAP)
    write_json(
        meta_dir / "textbook_stats.json",
        {
            "versionCount": len(version_records),
            "sourceVersionCount": sum(1 for item in version_records if item["sourceDir"]),
            "sectionMarkdownCount": sum(item["sectionCount"] for item in version_records),
        },
    )
    alias_dir = KB_DIR / "_merged_aliases"
    alias_dir.mkdir(parents=True, exist_ok=True)
    write_text(alias_dir / "data_structure.md", build_alias_data_structure())


if __name__ == "__main__":
    main()
