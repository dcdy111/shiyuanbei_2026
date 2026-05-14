from __future__ import annotations

import hashlib
import re
from pathlib import Path


SKIP_FILE_NAMES = {
    "data_structure.md",
    "source_index.md",
    "source_digest.md",
    "catalog.md",
}

TEXTBOOK_KEYWORDS = (
    "宇宙航行",
    "万有引力",
    "第一宇宙速度",
    "第二宇宙速度",
    "第三宇宙速度",
    "卫星",
    "轨道",
    "开普勒",
    "向心力",
)


class ArchiveCatalogService:
    def __init__(self, knowledge_root: str):
        self.root = Path(knowledge_root)

    def list_entries(self) -> list[dict]:
        items: list[dict] = []
        items.extend(self._scan_scientists())
        items.extend(self._scan_assets())
        items.extend(self._scan_timelines())
        items.extend(self._scan_relations())
        items.extend(self._scan_answer_cards())
        items.extend(self._scan_case_designs())
        items.extend(self._scan_textbooks())
        items.sort(key=lambda item: (self._category_rank(item["category"]), item["title"]))
        return items

    def _scan_scientists(self) -> list[dict]:
        base = self.root / "qa_support" / "scientists"
        return [self._build_markdown_entry("scientist", path) for path in self._iter_markdown_files(base)]

    def _scan_assets(self) -> list[dict]:
        base = self.root / "qa_support" / "assets"
        return [self._build_markdown_entry("technology", path) for path in self._iter_markdown_files(base)]

    def _scan_timelines(self) -> list[dict]:
        base = self.root / "qa_support" / "timeline"
        return [self._build_markdown_entry("timeline", path) for path in self._iter_markdown_files(base)]

    def _scan_relations(self) -> list[dict]:
        base = self.root / "qa_support" / "relations"
        return [self._build_markdown_entry("case", path) for path in self._iter_markdown_files(base)]

    def _scan_answer_cards(self) -> list[dict]:
        base = self.root / "qa_support" / "answer_cards"
        return [self._build_markdown_entry("textbook", path) for path in self._iter_markdown_files(base)]

    def _scan_case_designs(self) -> list[dict]:
        root = self.root / "case_designs"
        items: list[dict] = []
        if not root.exists():
            return items
        for theme_dir in sorted(item for item in root.iterdir() if item.is_dir() and not item.name.startswith("_")):
            for name in ["high-quality-case-digest.md", "interaction-design-rules.md", "narrative-prompt-pack.md", "source_index.md"]:
                path = theme_dir / name
                if path.exists():
                    items.append(self._build_markdown_entry("case", path, title_prefix=f"{theme_dir.name} · "))
        return items

    def _scan_textbooks(self) -> list[dict]:
        root = self.root / "textbooks"
        items: list[dict] = []
        if not root.exists():
            return items
        for path in root.rglob("section.md"):
            normalized_path = str(path).replace("\\", "/")
            if "/_" in normalized_path or any(part.startswith("_") for part in path.parts):
                continue
            text = self._read_markdown(path)
            haystack = f"{normalized_path}\n{text}"
            if not any(keyword in haystack for keyword in TEXTBOOK_KEYWORDS):
                continue
            items.append(self._build_markdown_entry("textbook", path, title_prefix="教材 · "))
        return items[:24]

    def _iter_markdown_files(self, base: Path):
        if not base.exists():
            return []
        return [
            path
            for path in sorted(base.glob("*.md"))
            if path.name not in SKIP_FILE_NAMES
        ]

    def _build_markdown_entry(self, category: str, path: Path, title_prefix: str = "") -> dict:
        content = self._read_markdown(path)
        title = self._extract_title(content) or self._format_title_from_name(path.stem)
        rel = path.relative_to(self.root).as_posix()
        digest = hashlib.md5(rel.encode("utf-8")).hexdigest()[:10]
        return {
            "id": f"{category}-{digest}",
            "category": category,
            "title": f"{title_prefix}{title}",
            "slug": rel.replace("/", "-").replace(".", "-"),
            "content": content,
            "sourcePath": rel,
        }

    def _extract_title(self, markdown: str) -> str:
        for line in markdown.splitlines():
            stripped = line.strip()
            if stripped.startswith("#"):
                return stripped.lstrip("#").strip()
        return ""

    def _format_title_from_name(self, value: str) -> str:
        title = value.replace("-", " ").replace("_", " ").strip()
        title = re.sub(r"\s+", " ", title)
        return title

    def _read_markdown(self, path: Path) -> str:
        return path.read_text(encoding="utf-8").strip()

    def _category_rank(self, category: str) -> int:
        order = {
            "scientist": 1,
            "technology": 2,
            "textbook": 3,
            "case": 4,
            "timeline": 5,
        }
        return order.get(category, 99)
