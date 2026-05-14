from copy import deepcopy


def _resolve_story_id(story_payload, fallback_id=None):
    story_id = (story_payload or {}).get("id")
    if story_id:
        return str(story_id)
    if fallback_id:
        return str(fallback_id)
    return "draft"


def build_published_story(story_payload, classroom_ids, classroom_codes=None, fallback_id=None):
    story = deepcopy(story_payload)
    story["id"] = _resolve_story_id(story, fallback_id=fallback_id)
    story["status"] = "published"
    story["classroomIds"] = classroom_ids
    story["publishAssets"] = {
        "shareLink": f"/student/preview/{story['id']}",
        "classCode": classroom_codes[0] if classroom_codes else "待绑定",
        "qrHint": "发布后可通过班级码或学生端预览链接进入。",
    }
    story["publishAssets"]["classCodes"] = classroom_codes or []
    return story


def duplicate_draft_payload(story_payload, fallback_id=None):
    story = deepcopy(story_payload)
    story["id"] = f"{_resolve_story_id(story, fallback_id=fallback_id)}-copy"
    story["title"] = f"{story['title']}（副本）"
    story["status"] = "draft"
    return story
