from __future__ import annotations

from typing import List, Literal

from pydantic import BaseModel, Field


class IntentAnalysis(BaseModel):
    mode: Literal["qa", "generate_story", "rewrite_scene"]
    task_type: Literal["new_story", "qa", "revise_existing_scene", "revise_story"]
    teacher_goal: str = Field(default="", alias="teacherGoal")
    constraints: List[str] = Field(default_factory=list)
    focus_knowledge_points: List[str] = Field(default_factory=list, alias="focusKnowledgePoints")
    focus_dimensions: List[str] = Field(default_factory=list, alias="focusDimensions")
    needs_case_support: bool = Field(default=True, alias="needsCaseSupport")
    needs_textbook_support: bool = Field(default=True, alias="needsTextbookSupport")
    needs_template_support: bool = Field(default=True, alias="needsTemplateSupport")
    needs_gallery_support: bool = Field(default=False, alias="needsGallerySupport")
    needs_teacher_confirmation: bool = Field(default=False, alias="needsTeacherConfirmation")
    rationale: str = ""


class RetrievalPlan(BaseModel):
    domains: List[Literal["textbook", "case", "template", "gallery", "qa_local"]] = Field(default_factory=list)
    primary_keywords: List[str] = Field(default_factory=list, alias="primaryKeywords")
    chapter_focus: str = Field(default="", alias="chapterFocus")
    section_focus: str = Field(default="", alias="sectionFocus")
    planning_notes: List[str] = Field(default_factory=list, alias="planningNotes")


class OutlineScenePlan(BaseModel):
    id: str
    chapter: str
    title: str
    scene_label: str = Field(alias="sceneLabel")
    challenge_type: Literal["science", "spirit"] = Field(alias="challengeType")
    scene_goal: str = Field(default="", alias="sceneGoal")
    evidence_focus: str = Field(default="", alias="evidenceFocus")
    knowledge_targets: List[str] = Field(default_factory=list, alias="knowledgeTargets")
    dimension_targets: List[str] = Field(default_factory=list, alias="dimensionTargets")


class StoryOutlinePlan(BaseModel):
    title: str
    theme: str
    synopsis: str
    scenes: List[OutlineScenePlan] = Field(default_factory=list)
    teacher_notes: List[str] = Field(default_factory=list, alias="teacherNotes")


class SceneRewritePlan(BaseModel):
    scene_id: str = Field(alias="sceneId")
    rewrite_focus: str = Field(alias="rewriteFocus")
    must_keep: List[str] = Field(default_factory=list, alias="mustKeep")
    must_adjust: List[str] = Field(default_factory=list, alias="mustAdjust")
