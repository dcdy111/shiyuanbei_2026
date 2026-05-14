from __future__ import annotations

from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator


DEFAULT_DIMENSIONS = ["爱国", "创新", "求实", "奉献", "协同", "育人"]


class StoryOption(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str
    label: str
    result: str
    correct: Optional[bool] = None
    spirit_score: Optional[Dict[str, int]] = Field(default=None, alias="spiritScore")


class StoryChallenge(BaseModel):
    model_config = ConfigDict(extra="allow")
    type: Literal["science", "spirit"]
    prompt: str
    explanation: str
    options: List[StoryOption]


class StoryScene(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str
    chapter: str
    title: str
    scene_label: str = Field(alias="sceneLabel")
    narrative: str
    challenge: StoryChallenge
    scene_visual_intent: Optional[str] = Field(default=None, alias="sceneVisualIntent")
    image_prompt: Optional[str] = Field(default=None, alias="imagePrompt")


class StoryCard(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str
    name: str
    intro: str
    tags: List[str] = Field(default_factory=list)
    avatar_prompt: Optional[str] = Field(default=None, alias="avatarPrompt")


class StoryDraft(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str
    title: str
    theme: str
    subject: str
    textbook_version: str = Field(alias="textbookVersion")
    chapter: str
    section: str
    knowledge_points: List[str] = Field(default_factory=list, alias="knowledgePoints")
    selected_dimensions: List[str] = Field(default_factory=lambda: list(DEFAULT_DIMENSIONS), alias="selectedDimensions")
    scenes: List[StoryScene]
    card: Optional[StoryCard] = None
    knowledge_summary: Optional[str] = Field(default=None, alias="knowledgeSummary")
    case_summary: Optional[str] = Field(default=None, alias="caseSummary")
    source_template: Optional[str] = Field(default=None, alias="sourceTemplate")
    teacher_notes: List[str] = Field(default_factory=list, alias="teacherNotes")
    verification: Optional[Dict[str, object]] = None

    @model_validator(mode="after")
    def validate_story_rules(self) -> "StoryDraft":
        science_scenes = [scene for scene in self.scenes if scene.challenge.type == "science"]
        spirit_scenes = [scene for scene in self.scenes if scene.challenge.type == "spirit"]
        if not science_scenes:
            raise ValueError("至少需要 1 个科学抉择节点。")
        if not spirit_scenes:
            raise ValueError("至少需要 1 个精神抉择节点。")
        if not any(any(option.correct for option in scene.challenge.options) for scene in science_scenes):
            raise ValueError("至少需要 1 个科学节点包含正确选项。")
        for scene in spirit_scenes:
            if not any(option.spirit_score for option in scene.challenge.options):
                raise ValueError(f"精神节点 {scene.id} 缺少精神维度分值。")
        return self
