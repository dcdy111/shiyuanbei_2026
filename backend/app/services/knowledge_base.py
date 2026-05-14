from __future__ import annotations

import json
import re
from copy import deepcopy
from functools import lru_cache
from pathlib import Path
from typing import Iterable, Optional

INDEX_FILE_NAMES = {"data_structure.md", "catalog.md", "source_digest.md", "chapter_index.json", "volume_index.json"}
COMMON_PHYSICS_KNOWLEDGE_TERMS = [
    "第一宇宙速度",
    "第二宇宙速度",
    "第三宇宙速度",
    "万有引力提供向心力",
    "万有引力定律",
    "开普勒第一定律",
    "开普勒第二定律",
    "开普勒第三定律",
    "卫星轨道",
    "宇宙航行",
    "向心力",
    "向心加速度",
    "圆周运动",
    "机械能守恒定律",
    "动能定理",
    "重力势能",
    "功与功率",
    "平抛运动",
    "斜抛运动",
    "简谐运动",
    "回复力",
    "振动能量",
    "动量守恒定律",
    "冲量",
    "电场强度",
    "电势差",
    "法拉第电磁感应定律",
    "楞次定律",
    "自感",
    "交变电流",
    "变压器",
    "电能的传输",
    "光电效应",
    "波粒二象性",
    "热力学第一定律",
    "热力学第二定律",
]


class KnowledgeBaseService:
    def __init__(self, knowledge_root):
        self.root = Path(knowledge_root)

    def get_section_concept_aliases(self, knowledge_path: str) -> list[str]:
        raw_path = str(knowledge_path or "").strip().replace("\\", "/")
        if not raw_path:
            return []
        indexed_aliases = self._load_indexed_section_concept_aliases(raw_path)
        if indexed_aliases:
            return indexed_aliases
        section_dir = self.root / raw_path
        if section_dir.is_file():
            section_dir = section_dir.parent
        if not section_dir.exists() or not section_dir.is_dir():
            return []
        aliases = self._extract_section_concept_aliases(section_dir)
        deduped: list[str] = []
        for item in aliases:
            cleaned = self._normalize_concept_alias(item)
            if cleaned and self._is_valid_concept_alias(cleaned) and cleaned not in deduped:
                deduped.append(cleaned)
        return deduped[:12]

    def _load_indexed_section_concept_aliases(self, raw_path: str) -> list[str]:
        relative_path = raw_path[len("textbooks/") :] if raw_path.startswith("textbooks/") else raw_path
        path_obj = Path(relative_path)
        if len(path_obj.parts) < 3:
            return []
        volume_dir = self.root / "textbooks" / path_obj.parts[0] / path_obj.parts[1]
        section_index_path = volume_dir / "section_index.json"
        if not section_index_path.exists():
            return []
        try:
            payload = json.loads(section_index_path.read_text(encoding="utf-8"))
        except Exception:
            return []
        canonical_keys = {
            f"textbooks/{relative_path}".replace("\\", "/"),
            relative_path.replace("\\", "/"),
        }
        for item in payload if isinstance(payload, list) else []:
            if not isinstance(item, dict):
                continue
            section_path = str(item.get("sectionPath", "")).replace("\\", "/")
            if section_path not in canonical_keys:
                continue
            aliases = []
            for alias in (item.get("conceptAliases") or []):
                cleaned = self._normalize_concept_alias(alias)
                if cleaned and self._is_valid_concept_alias(cleaned):
                    aliases.append(cleaned)
            if aliases:
                return aliases
        return []

    def get_index_summary(self):
        return {
            "knowledgeRoot": str(self.root),
            "exists": self.root.exists(),
            "domains": [item.name for item in self.root.iterdir() if item.is_dir()] if self.root.exists() else [],
        }

    def list_textbooks(self):
        return deepcopy(_cached_textbook_listing(str(self.root)))

    def _list_textbooks_uncached(self):
        root = self.root / "textbooks"
        items = []
        if not root.exists():
            return items
        for version_dir in sorted(item for item in root.iterdir() if item.is_dir() and not item.name.startswith("_")):
            hierarchy = self._build_textbook_hierarchy(version_dir)
            items.append(
                {
                    "version": version_dir.name,
                    "chapters": self.list_chapters(version_dir.name),
                    "dataStructurePath": str(version_dir / "data_structure.md"),
                    "volumes": hierarchy,
                }
            )
        return items

    def list_case_themes(self):
        return deepcopy(_cached_case_theme_listing(str(self.root)))

    def _list_case_themes_uncached(self):
        root = self.root / "case_designs"
        items = []
        if not root.exists():
            return items
        for theme_dir in sorted(item for item in root.iterdir() if item.is_dir() and not item.name.startswith("_")):
            items.append(
                {
                    "theme": theme_dir.name,
                    "label": theme_dir.name,
                    "path": str(theme_dir),
                    "summary": self._read_case_theme_summary(theme_dir),
                }
            )
        return items

    def list_chapters(self, version):
        version_dir = self.root / "textbooks" / version
        chapters = []
        if not version_dir.exists():
            return chapters
        for volume_dir in sorted(item for item in version_dir.iterdir() if item.is_dir() and not item.name.startswith("_")):
            for chapter_dir in sorted(item for item in volume_dir.iterdir() if item.is_dir() and not item.name.startswith("_")):
                for section_dir in sorted(item for item in chapter_dir.iterdir() if item.is_dir() and not item.name.startswith("_")):
                    title = self._strip_order_prefix(section_dir.name)
                    rel = section_dir.relative_to(version_dir)
                    chapters.append({"path": str(rel / "section.md").replace("\\", "/"), "title": title})
        return chapters

    def retrieve_textbook(self, payload):
        version = (payload.get("textbookVersion") or "").strip() or self._default_textbook_version()
        textbook_volume = payload.get("textbookVolume", "")
        keywords = self._collect_keywords(
            payload.get("retrievalKeywords"),
            payload.get("knowledgePoints"),
            payload.get("chapter"),
            payload.get("section"),
            payload.get("theme"),
        )
        chapter = payload.get("chapter", "")
        section = payload.get("section", "")
        trace = self._start_trace("textbook")
        trace.append(self._trace_step("root_index", path=self.root / "data_structure.md", note="已从 knowledge/data_structure.md 进入教材检索"))

        textbooks_root = self.root / "textbooks"
        trace.append(self._trace_step("domain_index", path=textbooks_root / "data_structure.md", domain="textbooks", note="已进入教材总索引"))
        version_dir = textbooks_root / version
        if not version_dir.exists():
            return self._empty_result("textbook", trace, note=f"未找到教材版本：{version}")
        trace.append(self._trace_step("version_index", path=version_dir / "data_structure.md", domain="textbooks", note=f"已定位教材版本：{version}"))

        volume_dir = self._resolve_volume_dir(version_dir, chapter, section, keywords, trace, textbook_volume)
        chapter_dir = self._resolve_chapter_dir(
            volume_dir,
            chapter,
            section,
            keywords,
            trace,
            payload.get("chapterPath"),
        ) if volume_dir else None
        section_dir = self._resolve_section_dir(
            chapter_dir,
            section,
            keywords,
            trace,
            payload.get("sectionPath"),
        ) if chapter_dir else None

        candidate_files = self._collect_textbook_candidates(version_dir, volume_dir, chapter_dir, section_dir, keywords)
        source_hits, snippets = self._search_candidate_files(candidate_files, keywords or [chapter, section], limit=8)
        trace.extend(self._build_hits_trace("textbook", source_hits))
        summary = "；".join(item["snippet"] for item in snippets[:2]) if snippets else "未找到精确教材片段，已返回当前教材路径。"
        return {
            "queryType": "textbook",
            "textbookVersion": version,
            "chapter": chapter,
            "section": section,
            "knowledgePoints": keywords,
            "matchedPaths": self._rank_paths(source_hits),
            "evidenceSnippets": snippets[:6],
            "knowledgeSummary": self._clip_text(summary, 320),
            "formulas": self._extract_formulas(" ".join(item["snippet"] for item in snippets)),
            "selectedHierarchy": {
                "version": version,
                "volume": volume_dir.name if volume_dir else textbook_volume,
                "chapter": chapter_dir.name if chapter_dir else chapter,
                "section": section_dir.name if section_dir else section,
                "sectionPath": self._to_textbook_relative_path(section_dir) if section_dir else "",
            },
            "retrievalTrace": trace,
            "skill": self._skill_meta("KBRetrieverTool"),
        }

    def _build_textbook_hierarchy(self, version_dir: Path) -> list[dict]:
        volumes = []
        for volume_dir in sorted(item for item in version_dir.iterdir() if item.is_dir() and not item.name.startswith("_")):
            section_index_map = self._load_volume_section_index_map(volume_dir)
            volume_item = {
                "name": volume_dir.name,
                "label": volume_dir.name,
                "path": self._to_textbook_relative_path(volume_dir),
                "dataStructurePath": str(volume_dir / "data_structure.md"),
                "chapters": [],
            }
            for chapter_dir in sorted(item for item in volume_dir.iterdir() if item.is_dir() and not item.name.startswith("_")):
                chapter_item = {
                    "name": chapter_dir.name,
                    "label": chapter_dir.name.replace("-", " ", 1),
                    "title": self._strip_order_prefix(chapter_dir.name),
                    "path": self._to_textbook_relative_path(chapter_dir),
                    "dataStructurePath": str(chapter_dir / "data_structure.md"),
                    "sections": [],
                }
                for section_dir in sorted(item for item in chapter_dir.iterdir() if item.is_dir() and not item.name.startswith("_")):
                    section_file = section_dir / "section.md"
                    preview = self._read_section_preview(section_file)
                    knowledge_points = self._resolve_section_knowledge_points(section_dir, section_index_map)
                    chapter_item["sections"].append(
                        {
                            "name": section_dir.name,
                            "label": self._section_display_label(section_dir.name),
                            "title": self._strip_order_prefix(section_dir.name),
                            "path": self._to_textbook_relative_path(section_dir),
                            "sectionFilePath": self._to_textbook_relative_path(section_file) if section_file.exists() else "",
                            "preview": preview,
                            "knowledgePoints": knowledge_points,
                        }
                    )
                volume_item["chapters"].append(chapter_item)
            volumes.append(volume_item)
        return volumes

    def retrieve_case(self, payload):
        theme = self._clean_text(payload.get("theme") or payload.get("exampleTheme") or "")
        team = payload.get("team") or payload.get("scientist") or "科学家团队"
        keywords = self._collect_keywords(payload.get("retrievalKeywords"), theme, team, "工程", "协同", "抉择")
        trace = self._start_trace("case")
        trace.append(self._trace_step("root_index", path=self.root / "data_structure.md", note="已从 knowledge/data_structure.md 进入案例设计库"))

        case_root = self.root / "case_designs"
        trace.append(self._trace_step("domain_index", path=case_root / "data_structure.md", domain="case_designs", note="已进入案例设计索引"))
        if not theme:
            return self._empty_result("case", trace, note="当前未指定案例主题，跳过本地案例增强。")
        base = case_root / theme
        if not base.exists():
            return self._empty_result("case", trace, note=f"未找到案例主题：{theme}")
        trace.append(self._trace_step("theme_index", path=base / "data_structure.md", domain="case_designs", note=f"已定位案例主题：{theme}"))

        candidate_files = self._collect_md_files(base, include_chunks=False)
        source_hits, snippets = self._search_candidate_files(candidate_files, keywords, limit=10)
        trace.extend(self._build_hits_trace("case", source_hits))
        timeline_path = base / "timeline.json"
        timeline = json.loads(timeline_path.read_text(encoding="utf-8")) if timeline_path.exists() else []
        return {
            "queryType": "case",
            "theme": theme,
            "team": team,
            "matchedPaths": self._rank_paths(source_hits),
            "evidenceSnippets": snippets[:8],
            "timelineSummary": timeline,
            "spiritContext": self._clip_text("；".join(item["snippet"] for item in snippets[:3]), 320) if snippets else f"已定位到 {theme} 案例目录。",
            "retrievalTrace": trace,
            "skill": self._skill_meta("CaseDesignRetrieverTool"),
        }

    def _read_case_theme_summary(self, theme_dir: Path) -> str:
        digest_path = theme_dir / "high-quality-case-digest.md"
        source_path = theme_dir / "data_structure.md"
        target = digest_path if digest_path.exists() else source_path
        if not target.exists():
            return ""
        lines = [line.strip() for line in target.read_text(encoding="utf-8").splitlines() if line.strip()]
        preview = []
        for line in lines:
            if line.startswith("#") or line.startswith("- "):
                continue
            preview.append(line)
            if len(" ".join(preview)) >= 72:
                break
        return self._clip_text(" ".join(preview), 88)

    def retrieve_qa(self, payload):
        question = payload.get("question", "")
        context_story = payload.get("storyTitle", "")
        keywords = self._keywords_from_question(question)
        route = self._infer_qa_route(question)
        target_person = self._extract_target_person(question) if route == "person" else ""
        trace = self._start_trace("qa")
        trace.append(self._trace_step("root_index", path=self.root / "data_structure.md", note="已从 knowledge/data_structure.md 进入问答检索"))

        qa_root = self.root / "qa_support"
        textbooks_root = self.root / "textbooks"
        trace.append(self._trace_step("domain_index", path=qa_root / "data_structure.md", domain="qa_support", note=f"问答路由：{route}"))

        candidates = []
        for domain, search_root in self._qa_search_roots(route):
            if not search_root.exists():
                continue
            trace.append(self._trace_step("candidate_root", path=search_root, domain=domain, note=f"缩小到目录：{search_root.name}"))
            files = self._collect_md_files(search_root, include_chunks=domain == "textbooks")
            for path in files[:120]:
                if path.name == "data_structure.md" or path.name in INDEX_FILE_NAMES:
                    continue
                if domain == "textbooks" and self._should_skip_doc(path, search_root):
                    continue
                text = self._clean_text(path.read_text(encoding="utf-8"))
                snippets = self._match_snippets(text, keywords)
                if snippets:
                    candidates.append(
                        {
                            "path": str(path),
                            "snippets": snippets[:2],
                            "domain": domain,
                            "score": self._score_qa_candidate(domain, path, snippets, keywords, target_person=target_person),
                        }
                    )
        candidates.sort(key=lambda item: item["score"], reverse=True)
        candidates = self._filter_qa_candidates(candidates, route=route, target_person=target_person)
        trace.extend(self._build_hits_trace("qa", candidates[:5], use_candidate_snippets=True))
        answer = "未在本地知识库中找到完全匹配答案，建议继续缩小问题范围。" if not candidates else "；".join(
            snippet["snippet"] for item in candidates[:3] for snippet in item["snippets"][:1]
        )
        return {
            "queryType": "qa",
            "route": route,
            "question": question,
            "storyTitle": context_story,
            "matchedPaths": [item["path"] for item in candidates[:5]],
            "evidenceSnippets": [snippet for item in candidates[:3] for snippet in item["snippets"]],
            "rankedCandidates": candidates[:8],
            "answer": answer,
            "needsOnlineFallback": self._qa_needs_online_fallback(candidates),
            "retrievalTrace": trace,
            "skill": self._skill_meta("QALocalRetrieverTool"),
        }

    def retrieve_gallery(self, payload):
        gallery_root = self.root / "gallery"
        keywords = self._collect_keywords(
            payload.get("retrievalKeywords"),
            payload.get("knowledgePoints"),
            payload.get("theme", ""),
            payload.get("chapter", ""),
            payload.get("section", ""),
        )
        trace = self._start_trace("gallery")
        trace.append(self._trace_step("root_index", path=self.root / "data_structure.md", note="已从 knowledge/data_structure.md 进入图库"))
        trace.append(self._trace_step("domain_index", path=gallery_root / "data_structure.md", domain="gallery", note="已进入图库索引"))

        candidate_dirs = [gallery_root / "prompt_records", gallery_root / "reference_images", gallery_root / "scene_images"]
        snippets = []
        path_hits = []
        for directory in candidate_dirs:
            if not directory.exists():
                continue
            trace.append(self._trace_step("candidate_root", path=directory, domain="gallery", note=f"缩小到目录：{directory.name}"))
            for path in self._collect_md_files(directory, include_chunks=False):
                if path.name == "data_structure.md":
                    continue
                text = self._clean_text(path.read_text(encoding="utf-8"))
                local_snippets = self._match_snippets(text, keywords)
                if local_snippets:
                    path_hits.append(self._build_path_hit(path, local_snippets, keywords))
                    snippets.extend(local_snippets[:3])
        snippets = self._dedupe_snippets(snippets)
        trace.extend(self._build_hits_trace("gallery", path_hits))
        paths = self._rank_paths(path_hits)
        return {
            "queryType": "gallery",
            "matchedPaths": paths[:10],
            "evidenceSnippets": snippets[:8],
            "referenceSummary": self._clip_text("；".join(item["snippet"] for item in snippets[:3]), 240) if snippets else "",
            "retrievalTrace": trace,
            "skill": self._skill_meta("GalleryRetrieverTool"),
        }

    def resolve_story_template(self, theme=""):
        normalized_theme = self._clean_text(theme or "")
        case_dir = self.root / "case_designs" / normalized_theme if normalized_theme else None
        case_theme_matched = bool(case_dir and case_dir.exists())
        filename = self._resolve_template_filename(normalized_theme)
        strategy = "case_enhanced"
        if not filename:
            filename = "story-template-generic-science.json"
            strategy = "generic_science"
        path = self.root / "templates" / "physics" / filename
        return {
            "theme": normalized_theme,
            "filename": filename,
            "path": str(path),
            "strategy": strategy,
            "caseThemeMatched": case_theme_matched,
            "resolvedCaseTheme": normalized_theme if case_theme_matched else "",
            "template": json.loads(path.read_text(encoding="utf-8")),
        }

    def _default_textbook_version(self) -> str:
        textbooks_root = self.root / "textbooks"
        if not textbooks_root.exists():
            return ""
        versions = sorted(item.name for item in textbooks_root.iterdir() if item.is_dir() and not item.name.startswith("_"))
        return versions[0] if versions else ""

    def _resolve_template_filename(self, normalized_theme: str) -> str:
        template_root = self.root / "templates" / "physics"
        if not normalized_theme or not template_root.exists():
            return ""

        normalized_target = self._normalize_text(normalized_theme)
        for path in sorted(template_root.glob("story-template-*.json")):
            if path.name == "story-template-generic-science.json":
                continue
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                continue
            aliases = {
                str(payload.get("scientist") or "").strip(),
                str(payload.get("theme") or "").strip(),
                str(payload.get("title") or "").strip(),
            }
            for role in payload.get("roles") or []:
                if isinstance(role, dict):
                    aliases.add(str(role.get("name") or "").strip())
            normalized_aliases = {self._normalize_text(item) for item in aliases if item}
            if normalized_target in normalized_aliases:
                return path.name
        return ""

    def load_title_rules(self):
        path = self.root / "templates" / "common" / "spirit-title-rules.json"
        return json.loads(path.read_text(encoding="utf-8"))

    def _resolve_volume_dir(
        self,
        version_dir: Path,
        chapter: str,
        section: str,
        keywords: list[str],
        trace: list[dict],
        textbook_volume: str = "",
    ) -> Optional[Path]:
        volume_dirs = [item for item in version_dir.iterdir() if item.is_dir() and not item.name.startswith("_")]
        if not volume_dirs:
            return None
        selected = None
        if textbook_volume:
            selected = next((item for item in volume_dirs if item.name == textbook_volume), None)
        for item in volume_dirs:
            if selected:
                break
            if any(self._soft_contains(chapter, item.name, marker) for marker in [item.name, self._extract_volume_token(chapter), self._extract_volume_token(section)]):
                selected = item
                break
        if not selected:
            scored = sorted(
                ((self._path_keyword_score(item, keywords + [chapter, section]), item) for item in volume_dirs),
                key=lambda pair: pair[0],
                reverse=True,
            )
            selected = scored[0][1]
        trace.append(self._trace_step("volume_index", path=selected / "data_structure.md", domain="textbooks", note=f"已缩小到册别：{selected.name}"))
        return selected

    def _resolve_chapter_dir(
        self,
        volume_dir: Path,
        chapter: str,
        section: str,
        keywords: list[str],
        trace: list[dict],
        chapter_path: str = "",
    ) -> Optional[Path]:
        chapter_dirs = [item for item in volume_dir.iterdir() if item.is_dir() and not item.name.startswith("_")]
        if not chapter_dirs:
            return None
        selected = None
        if chapter_path:
            selected = self._resolve_path_hint(volume_dir, chapter_path)
        aliases = self._outline_aliases(chapter or section, include_title_only=False) + [self._strip_order_prefix(chapter), self._strip_order_prefix(section)]
        for alias in aliases:
            if selected:
                break
            for item in chapter_dirs:
                if alias and self._normalize_text(alias) in self._normalize_text(item.name):
                    selected = item
                    break
            if selected:
                break
        if not selected:
            scored = sorted(
                ((self._path_keyword_score(item, keywords + [chapter, section]), item) for item in chapter_dirs),
                key=lambda pair: pair[0],
                reverse=True,
            )
            selected = scored[0][1]
        trace.append(self._trace_step("chapter_index", path=selected / "data_structure.md", domain="textbooks", note=f"已缩小到章节：{selected.name}"))
        return selected

    def _resolve_section_dir(
        self,
        chapter_dir: Path,
        section: str,
        keywords: list[str],
        trace: list[dict],
        section_path: str = "",
    ) -> Optional[Path]:
        section_dirs = [item for item in chapter_dir.iterdir() if item.is_dir() and not item.name.startswith("_")]
        if not section_dirs:
            return None
        selected = None
        if section_path:
            selected = self._resolve_path_hint(chapter_dir, section_path)
        aliases = self._outline_aliases(section, include_title_only=False) + [self._strip_order_prefix(section)]
        for alias in aliases:
            if selected:
                break
            for item in section_dirs:
                if alias and self._normalize_text(alias) in self._normalize_text(item.name):
                    selected = item
                    break
            if selected:
                break
        if not selected:
            scored = sorted(
                ((self._path_keyword_score(item, keywords + [section]), item) for item in section_dirs),
                key=lambda pair: pair[0],
                reverse=True,
            )
            selected = scored[0][1]
        trace.append(self._trace_step("section_entry", path=selected / "section.md", domain="textbooks", note=f"已定位小节：{selected.name}"))
        return selected

    def _collect_textbook_candidates(
        self,
        version_dir: Path,
        volume_dir: Optional[Path],
        chapter_dir: Optional[Path],
        section_dir: Optional[Path],
        keywords: list[str],
    ) -> list[Path]:
        if section_dir:
            files = [section_dir / "section.md"]
            chunk_dir = section_dir / "_chunks"
            if chunk_dir.exists():
                chunk_files = sorted(chunk_dir.glob("*.md"))
                matched_chunks = [path for path in chunk_files if self._path_keyword_score(path, keywords) > 0]
                files.extend(matched_chunks[:6] or chunk_files[:4])
            return [path for path in files if path.exists()]
        if chapter_dir:
            files = []
            for section_candidate in sorted(item for item in chapter_dir.iterdir() if item.is_dir()):
                section_file = section_candidate / "section.md"
                if section_file.exists():
                    files.append(section_file)
            return files[:12]
        if volume_dir:
            return self._collect_md_files(volume_dir, include_chunks=False)[:20]
        return self._collect_md_files(version_dir, include_chunks=False)[:24]

    def _search_candidate_files(self, candidate_files: Iterable[Path], keywords: list[str], limit: int = 8) -> tuple[list[dict], list[dict]]:
        source_hits = []
        snippets = []
        for path in candidate_files:
            text = self._clean_text(path.read_text(encoding="utf-8"))
            local_snippets = self._match_snippets(text, keywords)
            if not local_snippets:
                continue
            source_hits.append(self._build_path_hit(path, local_snippets, keywords))
            snippets.extend(local_snippets[:3])
            if len(snippets) >= limit:
                break
        return source_hits, self._dedupe_snippets(snippets)

    def _extract_knowledge_points_from_section(self, section_dir: Path) -> list[str]:
        explicit_points = self._load_explicit_knowledge_points(section_dir)
        if explicit_points:
            return explicit_points
        section_title = self._strip_order_prefix(section_dir.name)
        section_file = section_dir / "section.md"
        text_parts = [section_title]
        if section_file.exists():
            text_parts.append(section_file.read_text(encoding="utf-8"))
        chunk_dir = section_dir / "_chunks"
        if chunk_dir.exists():
            for chunk_file in sorted(chunk_dir.glob("*.md"))[:4]:
                text_parts.append(chunk_file.read_text(encoding="utf-8"))
        corpus = self._clean_text("\n".join(text_parts))
        normalized_corpus = self._normalize_text(corpus)

        candidates = [section_title]
        for term in COMMON_PHYSICS_KNOWLEDGE_TERMS:
            if self._normalize_text(term) in normalized_corpus and term not in candidates:
                candidates.append(term)
        return candidates[:6]

    def _extract_section_concept_aliases(self, section_dir: Path) -> list[str]:
        section_title = self._strip_order_prefix(section_dir.name)
        aliases = [section_title]

        text_parts = []
        section_file = section_dir / "section.md"
        if section_file.exists():
            text_parts.append(section_file.read_text(encoding="utf-8"))
        chunk_dir = section_dir / "_chunks"
        if chunk_dir.exists():
            for chunk_file in sorted(chunk_dir.glob("*.md"))[:4]:
                text_parts.append(chunk_file.read_text(encoding="utf-8"))
        corpus = self._clean_text("\n".join(text_parts))
        normalized_corpus = self._normalize_text(corpus)

        for point in self._extract_knowledge_points_from_section(section_dir):
            if point not in aliases:
                aliases.append(point)

        # Extract short heading-like lines and definitional concepts directly from the section content.
        lines = [line.strip() for line in corpus.splitlines()]
        for line in lines:
            candidate = re.sub(r"^[#\-\d.\s（）()]+", "", line).strip()
            candidate = self._normalize_concept_alias(candidate)
            if not candidate:
                continue
            if not self._is_valid_concept_alias(candidate):
                continue
            if candidate not in aliases:
                aliases.append(candidate)

        definitional_patterns = [
            r"叫做([^\s，。；（）()]{2,12})",
            r"就是([^\s，。；（）()]{2,12})",
            r"引入了一个[^\n]{0,16}?物理量[^\n]{0,8}?就是([^\s，。；（）()]{2,12})",
        ]
        for pattern in definitional_patterns:
            for match in re.findall(pattern, corpus):
                candidate = self._normalize_concept_alias(match)
                if not self._is_valid_concept_alias(candidate):
                    continue
                if candidate and candidate not in aliases:
                    aliases.append(candidate)

        for term in COMMON_PHYSICS_KNOWLEDGE_TERMS:
            normalized_term = self._normalize_text(term)
            if normalized_term in normalized_corpus and term not in aliases:
                aliases.append(term)

        cleaned_aliases: list[str] = []
        for alias in aliases:
            cleaned = self._normalize_concept_alias(alias)
            if cleaned and self._is_valid_concept_alias(cleaned) and cleaned not in cleaned_aliases:
                cleaned_aliases.append(cleaned)
        return cleaned_aliases

    def _load_volume_section_index_map(self, volume_dir: Path) -> dict[str, dict]:
        section_index_path = volume_dir / "section_index.json"
        if not section_index_path.exists():
            return {}
        try:
            payload = json.loads(section_index_path.read_text(encoding="utf-8"))
        except Exception:
            return {}
        mapping = {}
        for item in payload if isinstance(payload, list) else []:
            if not isinstance(item, dict):
                continue
            section_path = str(item.get("sectionPath", "")).replace("\\", "/")
            if section_path:
                mapping[section_path] = item
        return mapping

    def _resolve_section_knowledge_points(self, section_dir: Path, section_index_map: dict[str, dict]) -> list[str]:
        relative_path = self._to_textbook_relative_path(section_dir)
        index_keys = [
            f"textbooks/{relative_path}".replace("\\", "/"),
            relative_path.replace("\\", "/"),
        ]
        for key in index_keys:
            entry = section_index_map.get(key)
            if not entry:
                continue
            points = [str(item).strip() for item in (entry.get("knowledgePoints") or []) if str(item).strip()]
            if points:
                return points
        return self._extract_knowledge_points_from_section(section_dir)

    def _load_explicit_knowledge_points(self, section_dir: Path) -> list[str]:
        json_path = section_dir / "knowledge_points.json"
        if json_path.exists():
            try:
                payload = json.loads(json_path.read_text(encoding="utf-8"))
                if isinstance(payload, dict):
                    points = payload.get("knowledgePoints", [])
                elif isinstance(payload, list):
                    points = payload
                else:
                    points = []
                return [str(item).strip() for item in points if str(item).strip()]
            except Exception:
                return []
        return []

    def _collect_md_files(self, root: Path, include_chunks: bool) -> list[Path]:
        results = []
        if not root.exists():
            return results
        for path in sorted(root.rglob("*.md")):
            if path.name == "data_structure.md":
                continue
            if not include_chunks and "_chunks" in path.parts:
                continue
            results.append(path)
        return results

    def _build_hits_trace(self, domain: str, hits: list[dict], use_candidate_snippets: bool = False) -> list[dict]:
        trace = []
        for item in hits[:3]:
            path = item["path"]
            note = ""
            if use_candidate_snippets:
                note = item.get("snippets", [{}])[0].get("snippet", "已命中相关内容")
            trace.append(self._trace_step("file_hit", path=path, domain=domain, note=note or "已命中业务文件"))
        if not trace:
            trace.append(self._trace_step("file_miss", domain=domain, note="分层索引已走完，但未命中更直接文件"))
        return trace

    def _trace_step(self, step: str, path: Optional[Path] = None, note: str = "", domain: str = "") -> dict:
        payload = {"step": step, "note": note}
        if path:
            payload["path"] = str(path)
        if domain:
            payload["domain"] = domain
        return payload

    def _start_trace(self, query_type: str) -> list[dict]:
        return [self._trace_step("skill_enter", path=self.root, note=f"使用 kb-retriever 渐进式检索：{query_type}")]

    def _skill_meta(self, tool_name: str) -> dict:
        return {"name": "kb-retriever", "tool": tool_name, "root": str(self.root), "strategy": "index-first-progressive"}

    def _empty_result(self, query_type: str, trace: list[dict], note: str):
        trace.append(self._trace_step("retrieval_empty", note=note))
        return {
            "queryType": query_type,
            "matchedPaths": [],
            "evidenceSnippets": [],
            "retrievalTrace": trace,
            "skill": self._skill_meta("KBRetrieverTool"),
        }

    def _match_snippets(self, text, keywords):
        lines = [self._clean_text(line.strip()) for line in text.splitlines() if line.strip()]
        results = []
        normalized_keywords = [self._normalize_text(keyword) for keyword in keywords if keyword]
        for index, line in enumerate(lines):
            normalized_line = self._normalize_text(line)
            if any(keyword and keyword in normalized_line for keyword in normalized_keywords):
                start = max(index - 1, 0)
                end = min(index + 2, len(lines))
                results.append({"line": index + 1, "snippet": self._clip_text(self._clean_text(" ".join(lines[start:end])), 180)})
        return results[:10]

    def _read_section_preview(self, section_file: Path) -> str:
        if not section_file.exists():
            return ""
        lines = [line.strip() for line in section_file.read_text(encoding="utf-8").splitlines() if line.strip()]
        preview_lines = []
        for line in lines:
            if line.startswith("#") or line.startswith("- 版本：") or line.startswith("- 册别：") or line.startswith("- 章名：") or line.startswith("- 节名："):
                continue
            preview_lines.append(line)
            if len(" ".join(preview_lines)) >= 56:
                break
        return self._clip_text(" ".join(preview_lines), 64)

    def _section_display_label(self, section_name: str) -> str:
        match = re.match(r"^(\d+)[-－](.+)$", section_name or "")
        if match:
            return f"第{match.group(1)}节 {match.group(2)}"
        return section_name

    def _to_textbook_relative_path(self, path: Optional[Path]) -> str:
        if not path:
            return ""
        try:
            return str(path.relative_to(self.root / "textbooks")).replace("\\", "/")
        except ValueError:
            return str(path).replace("\\", "/")

    def _resolve_path_hint(self, root_dir: Path, hint: str) -> Optional[Path]:
        if not hint:
            return None
        hint_path = Path(str(hint).replace("/", "\\"))
        candidates = [hint_path, root_dir / hint_path.name]
        if hint_path.parts:
            candidates.append(root_dir / hint_path.parts[-1])
        for candidate in candidates:
            try:
                resolved = candidate.resolve()
            except Exception:
                resolved = candidate
            if resolved.exists() and resolved.is_dir():
                return resolved
        return None

    def _extract_formulas(self, text):
        patterns = re.findall(r"[A-Za-z]+\s*=\s*[^，。；\s]+", text)
        return list(dict.fromkeys(patterns))[:5]

    def _soft_contains(self, text, path_text, target):
        if not target:
            return False
        compact_target = self._normalize_text(target)
        return compact_target in self._normalize_text(text) or compact_target in self._normalize_text(path_text)

    def _normalize_text(self, value):
        return re.sub(r"[\s·\-—_]+", "", value or "")

    def _clean_text(self, value: str) -> str:
        cleaned = value or ""
        replacements = {
            "\u3000": " ",
            "\ufffd": "",
            "\ufeff": "",
            "\u2028": " ",
            "\u2029": " ",
            "\u00a0": " ",
            "￼": "",
            "◆": " ",
            "■": " ",
            "●": " ",
            "•": " ",
        }
        for old, new in replacements.items():
            cleaned = cleaned.replace(old, new)
        cleaned = re.sub(r"[^\u0009\u000A\u000D\u0020-\u007E\u4E00-\u9FFF\u3400-\u4DBF\u3000-\u303F\uFF00-\uFFEFα-ωΑ-ΩπΠ≈≤≥√×÷°℃]+", "", cleaned)
        cleaned = re.sub(r"#\s*", "", cleaned)
        cleaned = re.sub(r"文本块\s*\d+\s*", "", cleaned)
        cleaned = re.sub(r"-\s*版本：[^-]+-\s*册别：[^-]+-\s*章节：[^-]+-\s*小节：", "", cleaned)
        cleaned = cleaned.replace("v ", "v").replace("G ", "G").replace("R ", "R")
        cleaned = re.sub(r"[·•◆■●]{2,}", " ", cleaned)
        cleaned = re.sub(r"\s*[|¦]+\s*", " ", cleaned)
        cleaned = re.sub(r"\s+", " ", cleaned)
        return cleaned.strip()

    def _dedupe_snippets(self, snippets):
        seen = set()
        deduped = []
        for item in snippets:
            snippet = self._clean_text(item.get("snippet", ""))
            key = self._normalize_text(snippet)
            if not key or key in seen:
                continue
            seen.add(key)
            deduped.append({**item, "snippet": snippet})
        return deduped

    def _clip_text(self, value: str, limit: int) -> str:
        text = self._clean_text(value)
        if len(text) <= limit:
            return text
        return text[:limit].rstrip("，。；、 ") + "..."

    def _collect_keywords(self, *groups):
        merged = []
        for group in groups:
            if not group:
                continue
            if isinstance(group, (list, tuple, set)):
                merged.extend(group)
            else:
                merged.append(group)
        normalized = []
        for item in merged:
            text = self._clean_text(str(item))
            if text:
                normalized.append(text)
        return list(dict.fromkeys(normalized))

    def _build_path_hit(self, path: Path, snippets: list[dict], keywords: list[str], chapter: str = "", section: str = "") -> dict:
        return {
            "path": str(path),
            "score": self._score_path_hit(path, snippets, keywords, chapter=chapter, section=section),
        }

    def _score_path_hit(self, path: Path, snippets: list[dict], keywords: list[str], chapter: str = "", section: str = "") -> int:
        normalized_path = self._normalize_text(str(path))
        score = max(1, len(snippets) * 10)
        for keyword in keywords:
            normalized_keyword = self._normalize_text(keyword)
            if not normalized_keyword:
                continue
            if normalized_keyword in normalized_path:
                score += 30
            for snippet in snippets[:3]:
                normalized_snippet = self._normalize_text(snippet.get("snippet", ""))
                if normalized_keyword in normalized_snippet:
                    score += min(24, len(normalized_keyword) * 3)
        if path.name == "section.md":
            score += 20
        if chapter and self._path_matches_outline(str(path), chapter):
            score += 80
        if section and self._path_matches_outline(str(path), section):
            score += 140
        return score

    def _rank_paths(self, path_hits: list[dict], limit: int = 4) -> list[str]:
        best_scores = {}
        for item in path_hits:
            path = item["path"]
            score = item["score"]
            best_scores[path] = max(score, best_scores.get(path, 0))
        ranked = sorted(best_scores.items(), key=lambda item: (-item[1], item[0]))
        return [path for path, _ in ranked[:limit]]

    def _path_matches_outline(self, path_text: str, target: str) -> bool:
        normalized_path = self._normalize_text(path_text)
        for alias in self._outline_aliases(target, include_title_only=False):
            if alias and alias in normalized_path:
                return True
        return False

    def _outline_aliases(self, target: str, include_title_only: bool = True) -> list[str]:
        raw = self._normalize_text(target)
        aliases = [raw]
        stripped = re.sub(r"^第?[0-9一二三四五六七八九十百千]+[章节册单元课部分]", "", raw)
        if stripped and include_title_only:
            aliases.append(stripped)
        digit_title = re.sub(r"^第?([0-9一二三四五六七八九十百千]+)[章节册单元课部分](.+)$", r"\1\2", raw)
        if digit_title and digit_title != raw:
            aliases.append(digit_title)
        return list(dict.fromkeys(alias for alias in aliases if alias))

    def _keywords_from_question(self, question):
        base = [token for token in re.split(r"[，。？！、：；\s]", question) if token]
        cleaned = []
        cleanup_rules = [
            "是什么意思",
            "是什么",
            "是谁",
            "有什么关系",
            "有何关系",
            "为什么",
            "怎么理解",
            "如何理解",
            "是什么时候",
            "是什么样的",
        ]
        for token in base:
            reduced = token
            for marker in cleanup_rules:
                reduced = reduced.replace(marker, "")
            reduced = reduced.strip("的了吗呢呀")
            if reduced:
                cleaned.append(reduced)

        extra = []
        if "第一宇宙速度" in question:
            extra.extend(["第一宇宙速度", "万有引力", "向心力"])
        if "孙家栋" in question:
            extra.extend(["孙家栋", "航天", "总体设计", "卫星"])
        if "钱学森" in question:
            extra.extend(["钱学森", "航天"])
        if "赵九章" in question:
            extra.extend(["赵九章", "人造卫星", "651会议", "立项"])
        if "王希季" in question:
            extra.extend(["王希季", "长征一号", "运载火箭"])
        if "东方红一号" in question:
            extra.extend(["东方红一号", "卫星", "中国第一颗人造地球卫星", "长征一号", "东方红 乐曲"])
        if "长征一号" in question:
            extra.extend(["长征一号", "运载火箭", "预定轨道"])
        if "651会议" in question:
            extra.extend(["651会议", "卫星", "命名"])
        if "探空火箭" in question:
            extra.extend(["探空火箭", "技术积累", "长征一号"])
        if "返回式卫星" in question:
            extra.extend(["返回式卫星", "质量", "复盘"])
        if "东方红" in question and "乐曲" in question:
            extra.extend(["东方红 乐曲", "广播", "国家象征"])
        if any(marker in question for marker in ["关系", "关联", "负责", "主持", "总设计", "总负责人"]):
            extra.extend(["关系", "职责", "总体设计", "运载火箭", "卫星"])
        return list(dict.fromkeys(cleaned + base + extra))[:10]

    def _should_skip_doc(self, path, base):
        rel = path.relative_to(base)
        if path.name in {"data_structure.md", "catalog.md", "source_digest.md"}:
            return True
        if path.name == "section.md":
            return False
        if any(part.startswith("_") for part in rel.parts[:-2]):
            return True
        return False

    def _score_qa_candidate(self, domain, path, snippets, keywords, target_person: str = ""):
        score = 0
        normalized_path = self._normalize_text(str(path))
        if domain == "qa_support":
            score += 100
        if "answer_cards" in path.parts:
            score += 140
        if "scientists" in path.parts:
            score += 70
        if "relations" in path.parts:
            score += 85
        if "timeline" in path.parts:
            score += 40
        if "assets" in path.parts:
            score += 25

        for keyword in keywords:
            normalized_keyword = self._normalize_text(keyword)
            if not normalized_keyword:
                continue
            if normalized_keyword in normalized_path:
                score += 40
            for snippet in snippets:
                normalized_snippet = self._normalize_text(snippet["snippet"])
                if normalized_keyword in normalized_snippet:
                    score += min(len(normalized_keyword) * 4, 24)
                    if normalized_snippet.startswith(normalized_keyword):
                        score += 16

        question_text = "".join(keywords)
        filename_text = self._normalize_text(path.stem)
        relation_markers = ["关系", "关联", "负责", "主持", "总设计", "总负责人", "复盘"]
        relation_query = any(marker in question_text for marker in relation_markers)
        if relation_query:
            if "relations" in path.parts:
                score += 220
            elif "answer_cards" in path.parts:
                score -= 40
            elif "scientists" in path.parts:
                score -= 60
        if "钱学森" in question_text and "钱学森" in filename_text:
            score += 160
        elif "钱学森" in question_text:
            score -= 80
        if "孙家栋" in question_text and "孙家栋" in filename_text:
            score += 160
        elif "孙家栋" in question_text:
            score -= 80
        if "赵九章" in question_text and "赵九章" in filename_text:
            score += 160
        elif "赵九章" in question_text:
            score -= 80
        if "王希季" in question_text and "王希季" in filename_text:
            score += 160
        elif "王希季" in question_text:
            score -= 80
        if "东方红一号" in question_text and ("东方红一号" in filename_text or "dongfanghong" in filename_text.lower()):
            score += 180
        elif "东方红一号" in question_text:
            score -= 60
        if "第一宇宙速度" in question_text and ("第一宇宙速度" in filename_text or "firstcosmicvelocity" in filename_text.lower()):
            score += 180
        elif "第一宇宙速度" in question_text:
            score -= 60

        if target_person:
            normalized_target = self._normalize_text(target_person)
            target_aliases = self._person_query_aliases(target_person)
            other_people = ["钱学森", "孙家栋", "赵九章", "王希季"]
            if not any(alias in filename_text for alias in target_aliases):
                score -= 120
            for person in other_people:
                if person == target_person:
                    continue
                for alias in self._person_query_aliases(person):
                    if alias in filename_text:
                        score -= 140
                        break
            if "answer_cards" in path.parts and any(alias in filename_text for alias in target_aliases):
                score += 120
            if "scientists" in path.parts and any(alias in filename_text for alias in target_aliases):
                score += 80

        first_snippet = snippets[0]["snippet"] if snippets else ""
        if first_snippet.startswith("# ") or first_snippet.startswith("## "):
            score += 20
        return score

    def _filter_qa_candidates(self, candidates: list[dict], route: str, target_person: str = "") -> list[dict]:
        if route != "person" or not target_person:
            return candidates
        target_aliases = self._person_query_aliases(target_person)
        exact_candidates = []
        fallback_candidates = []
        for item in candidates:
            normalized_path = self._normalize_text(item.get("path", ""))
            snippet_text = self._normalize_text(" ".join(snippet.get("snippet", "") for snippet in item.get("snippets", [])))
            if any(alias in normalized_path or alias in snippet_text for alias in target_aliases):
                exact_candidates.append(item)
            else:
                fallback_candidates.append(item)
        if exact_candidates:
            return exact_candidates[:2]
        return candidates

    def _extract_target_person(self, question: str) -> str:
        for name in ["钱学森", "孙家栋", "赵九章", "王希季"]:
            if name in (question or ""):
                return name
        return ""

    def _person_query_aliases(self, person: str) -> list[str]:
        alias_map = {
            "钱学森": ["钱学森", "qianxuesen"],
            "孙家栋": ["孙家栋", "sunjiadong"],
            "赵九章": ["赵九章", "zhaojiuzhang"],
            "王希季": ["王希季", "wangxiji"],
        }
        aliases = alias_map.get(person, [person])
        return [self._normalize_text(item) for item in aliases if item]

    def _infer_qa_route(self, question: str) -> str:
        if any(name in question for name in ["钱学森", "孙家栋", "赵九章", "王希季"]):
            return "person"
        if any(keyword in question for keyword in ["第一宇宙速度", "第二宇宙速度", "万有引力", "向心力", "轨道", "卫星为什么", "入轨条件"]):
            return "concept"
        if any(keyword in question for keyword in ["东方红一号", "长征一号", "返回式卫星", "工程", "发射", "预定轨道", "质量复盘", "651会议", "探空火箭", "东方红乐曲", "国家象征"]):
            return "mission"
        return "general"

    def _qa_search_roots(self, route: str):
        qa_support = self.root / "qa_support"
        textbooks = self.root / "textbooks"
        if route == "person":
            return [
                ("qa_support", qa_support / "answer_cards"),
                ("qa_support", qa_support / "scientists"),
                ("qa_support", qa_support / "relations"),
                ("textbooks", textbooks),
            ]
        if route == "concept":
            return [
                ("qa_support", qa_support / "answer_cards"),
                ("qa_support", qa_support / "relations"),
                ("textbooks", textbooks),
                ("qa_support", qa_support / "assets"),
            ]
        if route == "mission":
            return [
                ("qa_support", qa_support / "answer_cards"),
                ("qa_support", qa_support / "relations"),
                ("qa_support", qa_support / "timeline"),
                ("qa_support", qa_support / "assets"),
                ("textbooks", textbooks),
            ]
        return [
            ("qa_support", qa_support / "answer_cards"),
            ("qa_support", qa_support / "relations"),
            ("textbooks", textbooks),
            ("qa_support", qa_support),
        ]

    def _qa_needs_online_fallback(self, candidates: list[dict]) -> bool:
        if not candidates:
            return True
        return candidates[0].get("score", 0) < 160

    def _path_keyword_score(self, path: Path, keywords: list[str]) -> int:
        normalized_path = self._normalize_text(str(path))
        score = 0
        for keyword in keywords:
            normalized = self._normalize_text(keyword)
            if normalized and normalized in normalized_path:
                score += max(4, len(normalized))
        return score

    def _extract_volume_token(self, text: str) -> str:
        value = self._clean_text(text or "")
        for marker in ["必修一", "必修二", "必修三", "选择性必修一", "选择性必修二", "选择性必修三"]:
            if marker in value:
                return marker
        return ""

    def _strip_order_prefix(self, text: str) -> str:
        value = self._clean_text(text or "")
        previous = None
        while previous != value:
            previous = value
            value = re.sub(r"^第?[0-9一二三四五六七八九十百千]+[章节册单元课部分][\-、.．]?\s*", "", value)
            value = re.sub(r"^[0-9一二三四五六七八九十百千]+[\-、.．]\s*", "", value)
        value = re.sub(r"^[\-、.．]\s*", "", value)
        return value

    def _normalize_concept_alias(self, text: str) -> str:
        value = self._strip_order_prefix(str(text or "").strip())
        value = re.sub(r"^[\-、.．:：]\s*", "", value)
        value = re.sub(r"\s+", "", value)
        return value

    def _is_valid_concept_alias(self, candidate: str) -> bool:
        if not candidate:
            return False
        if len(candidate) < 2 or len(candidate) > 14:
            return False
        if any(token in candidate for token in ["版本", "册别", "章节", "小节", "PDF", "文本块", "内容预览", "案例"]):
            return False
        if any(mark in candidate for mark in ["，", ",", "；", ";", "。", "？", "！", "：", "“", "”", "\"", "'"]):
            return False
        if re.search(r"[0-9A-Za-z]{4,}", candidate):
            return False
        if candidate.endswith(("的", "所", "了", "吗", "呢", "时")):
            return False
        if any(token in candidate for token in ["我们", "你", "他", "她", "它", "同学", "列车从", "请分析", "判断", "思考", "讨论", "如果", "因为", "需要", "可以", "必须"]):
            return False
        if "从" in candidate and "到" in candidate:
            return False
        if not re.fullmatch(r"[\u4e00-\u9fffA-Za-z0-9·\-（）()]+", candidate):
            return False
        return True


@lru_cache(maxsize=8)
def _cached_textbook_listing(knowledge_root: str):
    return KnowledgeBaseService(knowledge_root)._list_textbooks_uncached()


@lru_cache(maxsize=8)
def _cached_case_theme_listing(knowledge_root: str):
    return KnowledgeBaseService(knowledge_root)._list_case_themes_uncached()
