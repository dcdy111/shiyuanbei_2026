from __future__ import annotations

from ..schemas.asset import AssetPlan
from ..schemas.publish import PublishedStory
from ..schemas.qa import QAResponse
from ..schemas.story import StoryDraft


def validate_story(story_payload: dict) -> dict:
    story = StoryDraft.model_validate(story_payload)
    return story.model_dump(by_alias=True)


def validate_publish_payload(payload: dict) -> dict:
    story = PublishedStory.model_validate(payload)
    return story.model_dump(by_alias=True)


def validate_qa_payload(payload: dict) -> dict:
    item = QAResponse.model_validate(payload)
    return item.model_dump(by_alias=True)


def validate_asset_plan(payload: dict) -> dict:
    plan = AssetPlan.model_validate(payload)
    return plan.model_dump(by_alias=True)
