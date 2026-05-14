from __future__ import annotations

from typing import List

from pydantic import BaseModel, Field

from .story import StoryDraft


class PublishAssets(BaseModel):
    share_link: str = Field(alias="shareLink")
    class_code: str = Field(alias="classCode")
    qr_hint: str = Field(alias="qrHint")


class PublishedStory(StoryDraft):
    status: str = "published"
    classroom_ids: List[int] = Field(default_factory=list, alias="classroomIds")
    publish_assets: PublishAssets = Field(alias="publishAssets")
