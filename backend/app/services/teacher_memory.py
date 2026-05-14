from __future__ import annotations

from collections import Counter
from copy import deepcopy
from typing import Dict, List, Optional

from ..extensions import db
from ..models import TeacherPreference


DEFAULT_MEMORY = {
    "preferredTextbookVersion": "",
    "preferredTheme": "",
    "preferredDimensions": [],
    "preferredStyle": "",
    "commonKnowledgePoints": [],
    "recentDraftTitles": [],
    "manualEditHotspots": [],
    "sceneRewriteModes": [],
    "publishHistory": [],
}


class TeacherMemoryService:
    def load_profile(self, teacher_id: Optional[int]) -> dict:
        if not teacher_id:
            return deepcopy(DEFAULT_MEMORY)
        row = TeacherPreference.query.filter_by(teacher_id=teacher_id).first()
        if not row:
            return deepcopy(DEFAULT_MEMORY)
        profile = deepcopy(DEFAULT_MEMORY)
        profile.update(row.profile or {})
        return profile

    def apply_preferences(self, payload: dict, teacher_id: Optional[int]) -> dict:
        profile = self.load_profile(teacher_id)
        merged = deepcopy(payload)
        if not merged.get("textbookVersion") and profile.get("preferredTextbookVersion"):
            merged["textbookVersion"] = profile["preferredTextbookVersion"]
        if not merged.get("theme") and profile.get("preferredTheme"):
            merged["theme"] = profile["preferredTheme"]
        if not merged.get("selectedDimensions") and profile.get("preferredDimensions"):
            merged["selectedDimensions"] = profile["preferredDimensions"]
        if profile.get("preferredStyle") and not merged.get("requirements"):
            merged["requirements"] = f"教师历史风格偏好：{profile['preferredStyle']}"
        merged["memoryProfile"] = profile
        return merged

    def record_generation(self, teacher_id: Optional[int], payload: dict, story: dict):
        if not teacher_id:
            return
        profile = self.load_profile(teacher_id)
        profile["preferredTextbookVersion"] = payload.get("textbookVersion") or profile.get("preferredTextbookVersion", "")
        profile["preferredTheme"] = payload.get("theme") or profile.get("preferredTheme", "")
        profile["preferredStyle"] = self._extract_style(payload) or profile.get("preferredStyle", "")
        profile["preferredDimensions"] = self._merge_ranked_list(
            profile.get("preferredDimensions", []),
            story.get("selectedDimensions", []) or payload.get("selectedDimensions", []),
        )
        profile["commonKnowledgePoints"] = self._merge_ranked_list(
            profile.get("commonKnowledgePoints", []),
            story.get("knowledgePoints", []) or payload.get("knowledgePoints", []),
            limit=10,
        )
        profile["recentDraftTitles"] = self._append_recent(profile.get("recentDraftTitles", []), story.get("title"))
        self._save_profile(teacher_id, profile)

    def record_manual_edit(self, teacher_id: Optional[int], before_story: dict, after_story: dict):
        if not teacher_id:
            return
        profile = self.load_profile(teacher_id)
        hotspots = profile.get("manualEditHotspots", [])
        for field_name in self._diff_story_fields(before_story, after_story):
            hotspots.append(field_name)
        profile["manualEditHotspots"] = [item for item, _ in Counter(hotspots).most_common(10)]
        profile["recentDraftTitles"] = self._append_recent(profile.get("recentDraftTitles", []), after_story.get("title"))
        self._save_profile(teacher_id, profile)

    def record_scene_rewrite(self, teacher_id: Optional[int], payload: dict, story: dict):
        if not teacher_id:
            return
        profile = self.load_profile(teacher_id)
        modes = profile.get("sceneRewriteModes", [])
        mode = payload.get("rewriteMode")
        if mode:
            modes.append(mode)
        profile["sceneRewriteModes"] = [item for item, _ in Counter(modes).most_common(8)]
        profile["recentDraftTitles"] = self._append_recent(profile.get("recentDraftTitles", []), story.get("title"))
        self._save_profile(teacher_id, profile)

    def record_publish(self, teacher_id: Optional[int], story: dict, classroom_codes: List[str]):
        if not teacher_id:
            return
        profile = self.load_profile(teacher_id)
        history = profile.get("publishHistory", [])
        history.append(
            {
                "title": story.get("title"),
                "theme": story.get("theme"),
                "classroomCodes": classroom_codes,
            }
        )
        profile["publishHistory"] = history[-8:]
        self._save_profile(teacher_id, profile)

    def _save_profile(self, teacher_id: int, profile: dict):
        row = TeacherPreference.query.filter_by(teacher_id=teacher_id).first()
        if not row:
            row = TeacherPreference(teacher_id=teacher_id, profile=profile)
            db.session.add(row)
        else:
            row.profile = profile
        db.session.commit()

    def _append_recent(self, values: List[str], value: Optional[str], limit: int = 8) -> List[str]:
        if not value:
            return values
        normalized = [item for item in values if item != value]
        normalized.insert(0, value)
        return normalized[:limit]

    def _merge_ranked_list(self, existing: List[str], incoming: List[str], limit: int = 6) -> List[str]:
        counter = Counter(existing)
        counter.update([item for item in incoming if item])
        return [item for item, _ in counter.most_common(limit)]

    def _extract_style(self, payload: dict) -> str:
        requirements = str(payload.get("requirements") or "")
        for line in requirements.splitlines():
            if "风格" in line or "课堂" in line or "叙事" in line:
                return line.strip()
        return ""

    def _diff_story_fields(self, before_story: dict, after_story: dict) -> List[str]:
        changed = []
        comparable_fields = ["title", "theme", "chapter", "section", "knowledgePoints", "selectedDimensions", "endingConditions"]
        for field_name in comparable_fields:
            if before_story.get(field_name) != after_story.get(field_name):
                changed.append(field_name)
        before_scenes = before_story.get("scenes", [])
        after_scenes = after_story.get("scenes", [])
        if len(before_scenes) != len(after_scenes):
            changed.append("scenes.length")
        for before_scene, after_scene in zip(before_scenes, after_scenes):
            for field_name in ["title", "narrative"]:
                if before_scene.get(field_name) != after_scene.get(field_name):
                    changed.append(f"scene.{field_name}")
            before_challenge = before_scene.get("challenge", {})
            after_challenge = after_scene.get("challenge", {})
            for field_name in ["prompt", "explanation"]:
                if before_challenge.get(field_name) != after_challenge.get(field_name):
                    changed.append(f"challenge.{field_name}")
        return changed

