from __future__ import annotations

from typing import Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class AssetTask(BaseModel):
    model_config = ConfigDict(extra="allow")
    scene_id: str = Field(alias="sceneId")
    asset_type: str = Field(default="scene", alias="assetType")
    prompt: str
    reused_reference: Optional[str] = Field(default=None, alias="reusedReference")
    history_suggestion: Optional[str] = Field(default=None, alias="historySuggestion")
    replacement_suggestion: Optional[str] = Field(default=None, alias="replacementSuggestion")
    file_path: Optional[str] = Field(default=None, alias="filePath")
    reference_paths: List[str] = Field(default_factory=list, alias="referencePaths")
    meta: Dict[str, object] = Field(default_factory=dict)


class AssetPlan(BaseModel):
    model_config = ConfigDict(extra="allow")
    draft_id: Optional[int] = Field(default=None, alias="draftId")
    story_id: str = Field(alias="storyId")
    tasks: List[AssetTask]
