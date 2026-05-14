from __future__ import annotations

from collections import defaultdict
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[2]
WORKBOOK_DIR = ROOT / "materials" / "textbook_workbooks"
KB_DIR = ROOT / "knowledge" / "textbooks"
PROCESSED_DIR = ROOT / "knowledge" / "processed" / "excel_csv"


VERSION_META = {
    "人教版": {
        "volume": "必修二",
        "chapter_title": "第七章-万有引力与宇宙航行",
        "sections": {
            "7.1": "第1节-行星的运动与宇宙图景",
            "7.2": "第2节-万有引力定律",
            "7.3": "第3节-万有引力理论的成就",
            "7.4": "第4节-宇宙航行",
            "7.5": "第5节-航天拓展与科学精神",
        },
    },
    "沪教版": {
        "volume": "必修二",
        "chapter_title": "第六章-天体运动与万有引力",
        "sections": {
            "6.1": "第1节-地心说到日心说",
            "6.2": "第2节-开普勒定律与天体规律",
            "6.3": "第3节-万有引力与宇宙航行",
            "8.1": "第1节-天体发现与观测技术",
            "8.2": "第2节-航天应用与科学探究",
        },
    },
    "教科版": {
        "volume": "必修二",
        "chapter_title": "第三章-万有引力与航天",
        "sections": {
            "3.1": "第1节-人类对宇宙的认识",
            "3.2": "第2节-万有引力定律",
            "3.3": "第3节-万有引力理论的成就",
            "3.4": "第4节-宇宙航行",
            "3.5": "第5节-航天技术与科学精神",
            "5.1": "第1节-航天拓展阅读",
            "5.2": "第2节-天体测量与推断",
        },
    },
    "鲁科版": {
        "volume": "必修二",
        "chapter_title": "第四章-万有引力定律及航天",
        "sections": {
            "4.0": "导言-航天成就与时代背景",
            "4.1": "第1节-天体观测与宇宙模型",
            "4.2": "第2节-万有引力定律",
            "4.3": "第3节-宇宙航行",
            "5.0": "导言-航天拓展",
            "5.1": "第1节-航天技术与观测",
            "5.2": "第2节-航天应用与发展",
            "5.3": "第3节-航天精神与时代价值",
            "7.4": "拓展-跨章节知识联系",
        },
    },
    "粤教版": {
        "volume": "必修二",
        "chapter_title": "第三章-万有引力与航天",
        "sections": {
            "3.1": "第1节-人类对宇宙的认识",
            "3.2": "第2节-万有引力定律",
            "3.3": "第3节-万有引力理论的成就",
            "3.4": "第4节-宇宙航行",
            "3.5": "第5节-航天拓展与争论",
            "5.1": "第1节-科学方法与观测",
            "5.2": "第2节-实验与推理",
            "5.3": "第3节-航天应用与探究",
        },
    },
}


def slug(value: object) -> str:
    if pd.isna(value):
        return ""
    text = str(value).strip()
    if text.endswith(".0"):
        text = text[:-2]
    return text


def workbook_version(path: Path) -> str:
    name = path.stem
    start = name.find("（")
    end = name.find("）")
    return name[start + 1 : end]


def first_non_empty(row: pd.Series, columns: list[str]) -> str:
    for col in columns:
        if col in row and not pd.isna(row[col]) and str(row[col]).strip():
            return str(row[col]).strip()
    return ""


def normalize_cell(value: object) -> str:
    if pd.isna(value):
        return ""
    return str(value).strip()


def section_knowledge(rows: pd.DataFrame) -> list[str]:
    candidates = []
    for col in ["小主题ver1", "小主题ver2", "小主题ver3", "段落大意", "备注"]:
        if col in rows.columns:
            for value in rows[col].dropna().tolist():
                text = str(value).strip()
                if text and text not in {"-", "(空白)"}:
                    candidates.append(text)
    seen = []
    for item in candidates:
        if item not in seen:
            seen.append(item)
    return seen[:12]


def section_scientists(rows: pd.DataFrame) -> list[str]:
    names = []
    if "科学家" not in rows.columns:
        return names
    for value in rows["科学家"].dropna().tolist():
        text = str(value).replace("\n", " ").strip()
        if text and text not in names:
            names.append(text)
    return names[:12]


def section_spirits(rows: pd.DataFrame) -> list[str]:
    values = []
    for col in ["内涵一", "内涵二"]:
        if col in rows.columns:
            for value in rows[col].dropna().tolist():
                text = str(value).strip()
                if text and text not in {"-", "*", "nan"} and text not in values:
                    values.append(text)
    return values[:12]


def build_section_markdown(version: str, section_code: str, rows: pd.DataFrame) -> str:
    meta = VERSION_META[version]
    section_name = meta["sections"].get(section_code, f"第{section_code}节-待补标题")
    page_values = [normalize_cell(v) for v in rows.get("页码", pd.Series(dtype=str)).dropna().tolist()]
    page_values = list(dict.fromkeys([v for v in page_values if v]))
    knowledge_points = section_knowledge(rows)
    scientists = section_scientists(rows)
    spirit_tags = section_spirits(rows)

    lines = [
        f"# {section_name}",
        "",
        "## 基本信息",
        "",
        f"- 教材版本：{version}",
        f"- 册别：{meta['volume']}",
        f"- 章节：{meta['chapter_title']}",
        f"- 小节编号：{section_code}",
        f"- 相关页码：{'、'.join(page_values[:10]) if page_values else '待补'}",
        "",
        "## 可用于人工配置的知识点/主题线索",
        "",
    ]
    for item in knowledge_points:
        lines.append(f"- {item}")
    if not knowledge_points:
        lines.append("- 待补人工整理知识点")

    lines.extend(["", "## 涉及科学家/群体", ""])
    for name in scientists:
        lines.append(f"- {name}")
    if not scientists:
        lines.append("- 待补")

    lines.extend(["", "## 可映射的科学素养标签", ""])
    for tag in spirit_tags:
        lines.append(f"- {tag}")
    if not spirit_tags:
        lines.append("- 待补")

    lines.extend(
        [
            "",
            "## 教材内容摘录（用于局部检索）",
            "",
        ]
    )

    for index, (_, row) in enumerate(rows.iterrows(), start=1):
        location = first_non_empty(row, ["呈现位置"])
        summary = first_non_empty(row, ["段落大意", "小主题ver1", "小主题ver2", "小主题ver3", "备注"])
        scientist = first_non_empty(row, ["科学家"])
        content = first_non_empty(row, ["科学史内容（教学内容）"])
        if not content:
            continue
        lines.append(f"### 片段 {index}")
        lines.append("")
        if location:
            lines.append(f"- 呈现位置：{location}")
        if scientist:
            lines.append(f"- 科学家：{scientist}")
        if summary:
            lines.append(f"- 摘要标签：{summary}")
        lines.append(f"- 内容：{content}")
        lines.append("")

    return "\n".join(lines).strip() + "\n"


def build_version_index(version: str, section_codes: list[str]) -> str:
    meta = VERSION_META[version]
    lines = [
        f"# {version} 知识库索引",
        "",
        "## 用途",
        "",
        "- 本目录由教材内容载体工作簿自动整理生成，用于教师端教材选择与本地知识检索。",
        "- 当前版本以“万有引力与航天/宇宙航行”相关章节为主，适合东方红一号等航天主题剧本生成。",
        "",
        "## 目录结构",
        "",
        f"- 册别：`{meta['volume']}`",
        f"- 章节：`{meta['chapter_title']}`",
        "",
        "## 小节列表",
        "",
    ]
    for code in section_codes:
        section_name = meta["sections"].get(code, f"第{code}节-待补标题")
        lines.append(f"- `{meta['volume']}/{meta['chapter_title']}/{section_name}.md`")
    return "\n".join(lines).strip() + "\n"


def main() -> None:
    KB_DIR.mkdir(parents=True, exist_ok=True)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    version_sections: dict[str, list[str]] = defaultdict(list)

    for workbook in sorted(WORKBOOK_DIR.glob("*.xlsx")):
        version = workbook_version(workbook)
        if version not in VERSION_META:
            continue

        preview_path = PROCESSED_DIR / f"{version}-preview.csv"
        df = pd.read_excel(workbook)
        df.to_csv(preview_path, index=False, encoding="utf-8-sig")

        meta = VERSION_META[version]
        version_dir = KB_DIR / version / meta["volume"] / meta["chapter_title"]
        version_dir.mkdir(parents=True, exist_ok=True)

        section_codes = sorted({slug(v) for v in df["章节"].dropna().tolist() if slug(v)}, key=str)
        version_sections[version] = section_codes

        for section_code in section_codes:
            section_rows = df[df["章节"].apply(slug) == section_code].copy()
            section_name = meta["sections"].get(section_code, f"第{section_code}节-待补标题")
            file_path = version_dir / f"{section_name}.md"
            file_path.write_text(build_section_markdown(version, section_code, section_rows), encoding="utf-8")

        (KB_DIR / version / "data_structure.md").write_text(build_version_index(version, section_codes), encoding="utf-8")

    root_lines = [
        "# 教材知识库索引",
        "",
        "## 用途",
        "",
        "- 面向教师端教材章节选择、知识点检索和剧情生成。",
        "- 数据主来源为 `materials/textbook_workbooks/` 中的 5 份内容载体工作簿。",
        "- 所有版本均按“版本 -> 册别 -> 章节 -> 小节 Markdown”整理，便于 kb-retriever 分层检索。",
        "",
        "## 已整理版本",
        "",
    ]
    for version in sorted(version_sections):
        meta = VERSION_META[version]
        root_lines.append(f"- `{version}/`：{meta['volume']} / {meta['chapter_title']}")
    (KB_DIR / "data_structure.md").write_text("\n".join(root_lines).strip() + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
