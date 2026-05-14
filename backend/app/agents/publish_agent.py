from __future__ import annotations

from ..services.story_generator import build_published_story


class PublishFormatterAgent:
    def publish(self, story_payload: dict, classroom_ids, classroom_codes=None, fallback_id=None) -> dict:
        return build_published_story(
            story_payload,
            classroom_ids,
            classroom_codes=classroom_codes,
            fallback_id=fallback_id,
        )
