from __future__ import annotations

from copy import deepcopy


TITLE_SLOTS = [
    {
        "key": "perfect_patriot_dedication",
        "scienceRule": "3/3",
        "spiritRule": ["爱国", "奉献"],
        "title": "星火擎旗者",
        "summary": "科学判断满分，精神高点落在爱国与奉献。",
        "epilogue": "你把判断、担当与行动拧成了一股绳，在关键抉择里稳稳扛起了使命。",
    },
    {
        "key": "perfect_innovation_collaboration",
        "scienceRule": "3/3",
        "spiritRule": ["创新", "协同"],
        "title": "轨道开拓者",
        "summary": "科学判断满分，精神高点落在创新与协同。",
        "epilogue": "你既敢提出新方案，也能把团队真正组织起来，把复杂任务一步步推到终点。",
    },
    {
        "key": "perfect_truth_teaching",
        "scienceRule": "3/3",
        "spiritRule": ["求实", "育人"],
        "title": "求实引航者",
        "summary": "科学判断满分，精神高点落在求实与育人。",
        "epilogue": "你尊重证据、尊重规律，也愿意把理解传递给同伴，让探索更扎实地发生。",
    },
    {
        "key": "good_patriot_truth",
        "scienceRule": "2/3",
        "spiritRule": ["爱国", "求实"],
        "title": "问天求索者",
        "summary": "科学判断接近满分，精神高点落在爱国与求实。",
        "epilogue": "你在修正里继续前进，没有被一时偏差带走方向，反而更靠近真正的答案。",
    },
    {
        "key": "good_collaboration_teaching",
        "scienceRule": "2/3",
        "spiritRule": ["协同", "育人"],
        "title": "共研引路人",
        "summary": "科学判断接近满分，精神高点落在协同与育人。",
        "epilogue": "你擅长连接同伴、分享理解，让一次次判断不只属于自己，也属于整个团队。",
    },
    {
        "key": "resilient_guardian",
        "scienceRule": "1/3 或 0/3",
        "spiritRule": [],
        "title": "韧性守望者",
        "summary": "仍在摸索阶段，但保持了继续探索的韧性。",
        "epilogue": "结果不是终点。你保住了继续追问、继续修正的勇气，这正是探索者最难得的品质。",
    },
]

SLOT_ORDER = [item["key"] for item in TITLE_SLOTS]


def title_slots():
    return deepcopy(TITLE_SLOTS)


def normalize_title_catalog(catalog):
    slot_map = {item["key"]: deepcopy(item) for item in TITLE_SLOTS}
    for raw in catalog or []:
        key = raw.get("key")
        if key not in slot_map:
            continue
        current = slot_map[key]
        current["title"] = (raw.get("title") or current["title"]).strip()
        current["summary"] = (raw.get("summary") or current["summary"]).strip()
        current["epilogue"] = (raw.get("epilogue") or current["epilogue"]).strip()
    return [slot_map[key] for key in SLOT_ORDER]


def ensure_story_title_catalog(story_payload, llm_service=None):
    existing = normalize_title_catalog((story_payload or {}).get("titleCatalog"))
    if _catalog_has_custom_content(existing):
        return existing
    generated = generate_story_title_catalog(story_payload, llm_service=llm_service)
    return normalize_title_catalog(generated)


def generate_story_title_catalog(story_payload, llm_service=None):
    fallback = _build_fallback_catalog(story_payload)
    if llm_service and getattr(llm_service, "enabled", False):
        generated = llm_service.chat_json(
            system_prompt=_catalog_generation_system_prompt(),
            user_prompt=_catalog_generation_user_prompt(story_payload, fallback),
            fallback={"titleCatalog": fallback},
        )
        normalized = normalize_title_catalog(generated.get("titleCatalog") if isinstance(generated, dict) else None)
        if _catalog_has_custom_content(normalized):
            return normalized
    return fallback


def resolve_title_result(science_correct, science_total, spirit_scores, catalog=None):
    normalized_catalog = normalize_title_catalog(catalog)
    top_spirits = _top_spirits(spirit_scores or {})
    top_set = set(top_spirits)
    if science_total and science_correct == science_total:
        matched = _match_slot("perfect_patriot_dedication", top_set, normalized_catalog) or _match_slot("perfect_innovation_collaboration", top_set, normalized_catalog) or _match_slot("perfect_truth_teaching", top_set, normalized_catalog)
        if matched:
            return _decorate_slot(matched, top_spirits)
    if science_total and science_correct == max(science_total - 1, 0):
        matched = _match_slot("good_patriot_truth", top_set, normalized_catalog) or _match_slot("good_collaboration_teaching", top_set, normalized_catalog)
        if matched:
            return _decorate_slot(matched, top_spirits)
    fallback = next(item for item in normalized_catalog if item["key"] == "resilient_guardian")
    return _decorate_slot(fallback, top_spirits)


def resolve_title_result_with_override(science_correct, science_total, spirit_scores, stored_title=None, catalog=None):
    normalized_catalog = normalize_title_catalog(catalog)
    if stored_title:
        matched = next((item for item in normalized_catalog if item["title"] == stored_title), None)
        if matched:
            return _decorate_slot(matched, _top_spirits(spirit_scores or {}))
    return resolve_title_result(science_correct, science_total, spirit_scores, catalog=normalized_catalog)


def _catalog_has_custom_content(catalog):
    default_map = {item["key"]: item for item in TITLE_SLOTS}
    for item in catalog or []:
        base = default_map.get(item["key"])
        if not base:
            continue
        if item["title"] != base["title"] or item["summary"] != base["summary"] or item["epilogue"] != base["epilogue"]:
            return True
    return False


def _build_fallback_catalog(story_payload):
    theme = (story_payload or {}).get("theme") or "当前剧情"
    chapter = (story_payload or {}).get("chapter") or ""
    knowledge_points = (story_payload or {}).get("knowledgePoints") or []
    knowledge_hint = "、".join(knowledge_points[:2]) if knowledge_points else "关键科学问题"
    scene_hint = chapter or theme
    keyword = _story_keyword(story_payload)
    customized = []
    for item in TITLE_SLOTS:
        slot = deepcopy(item)
        if slot["key"] == "perfect_patriot_dedication":
            slot["title"] = _compose_dynamic_title(keyword, "凌霄")
            slot["summary"] = f"在“{scene_hint}”中实现满分科学判断，精神高点落在爱国与奉献。"
            slot["epilogue"] = f"你在“{theme}”的关键时刻把责任扛在肩上，也把判断落在实处。面对 {knowledge_hint} 的压力，你展现了赤诚与担当。"
        elif slot["key"] == "perfect_innovation_collaboration":
            slot["title"] = _compose_dynamic_title(keyword, "铸星")
            slot["summary"] = f"在“{scene_hint}”中实现满分科学判断，精神高点落在创新与协同。"
            slot["epilogue"] = f"你在“{theme}”中既敢提出新方案，也能组织团队把它做成。围绕 {knowledge_hint} 的攻关，因为你的协同而更有力量。"
        elif slot["key"] == "perfect_truth_teaching":
            slot["title"] = _compose_dynamic_title(keyword, "传薪")
            slot["summary"] = f"在“{scene_hint}”中实现满分科学判断，精神高点落在求实与育人。"
            slot["epilogue"] = f"你在“{theme}”中保持了对证据与规律的尊重，也愿意把理解传递给同伴。围绕 {knowledge_hint} 的探索，因为你的求实而更扎实。"
        elif slot["key"] == "good_patriot_truth":
            slot["title"] = _compose_dynamic_title(keyword, "问天")
            slot["summary"] = f"在“{scene_hint}”中接近满分，精神高点落在爱国与求实。"
            slot["epilogue"] = f"你在“{theme}”里有过修正，也始终没有放弃对正确答案的追索。面对 {knowledge_hint}，你的信念和务实让你不断靠近真理。"
        elif slot["key"] == "good_collaboration_teaching":
            slot["title"] = _compose_dynamic_title(keyword, "引路")
            slot["summary"] = f"在“{scene_hint}”中接近满分，精神高点落在协同与育人。"
            slot["epilogue"] = f"你在“{theme}”中的每一步都不是独行。围绕 {knowledge_hint} 的推进，因为你愿意连接、愿意分享，团队才走得更稳。"
        elif slot["key"] == "resilient_guardian":
            slot["title"] = _compose_dynamic_title(keyword, "守望")
            slot["summary"] = f"在“{scene_hint}”中仍在摸索阶段，但保持了继续追问的勇气。"
            slot["epilogue"] = f"“{theme}”并不因为一次失误就拒绝你。面对 {knowledge_hint} 的难题，你选择继续站起来，这本身就是探索者最宝贵的品质。"
        customized.append(slot)
    return customized


def _story_keyword(story_payload):
    payload = story_payload or {}
    raw = payload.get("theme") or payload.get("title") or payload.get("chapter") or "剧情"
    text = str(raw).strip()
    for marker in ["：", ":", "-", "·", "(", "（", " "]:
        if marker in text:
            text = text.split(marker)[0].strip()
            if text:
                break
    sanitized = "".join(ch for ch in text if "\u4e00" <= ch <= "\u9fff" or ch.isalnum())
    if len(sanitized) >= 4:
        return sanitized[:4]
    if len(sanitized) >= 2:
        return sanitized
    points = payload.get("knowledgePoints") or []
    if points:
        point_text = "".join(ch for ch in str(points[0]) if "\u4e00" <= ch <= "\u9fff" or ch.isalnum())
        if len(point_text) >= 4:
            return point_text[:4]
        if len(point_text) >= 2:
            return point_text
    return "求知"


def _compose_dynamic_title(keyword, suffix):
    prefix = (keyword or "求知")[:4]
    if len(prefix) < 2:
        prefix = f"{prefix}行者"[:2]
    return f"{prefix}{suffix}"[:8]


def _catalog_generation_system_prompt():
    return (
        "你是中学科学叙事课程的称号设计助手。"
        "请基于给定剧情信息，为固定的 6 个称号槽位生成更贴合该剧情主题的称号文案。"
        "必须返回 JSON，对象结构为 {\"titleCatalog\": [...]}。"
        "每个元素只包含 key,title,summary,epilogue。"
        "key 只能使用既定的 6 个槽位 key。"
        "title 为 4-8 个汉字，summary 一句话，epilogue 1-2 句。"
        "不要修改科学规则与精神规则，它们由系统固定。"
    )


def _catalog_generation_user_prompt(story_payload, fallback):
    payload = story_payload or {}
    story_title = payload.get("title") or "未命名剧情"
    theme = payload.get("theme") or ""
    chapter = payload.get("chapter") or ""
    section = payload.get("section") or ""
    knowledge_points = payload.get("knowledgePoints") or []
    selected_dimensions = payload.get("selectedDimensions") or []
    scenes = payload.get("scenes") or []
    scene_titles = [scene.get("title") for scene in scenes[:5] if scene.get("title")]
    return (
        f"剧情标题：{story_title}\n"
        f"主题：{theme}\n"
        f"章节：{chapter}\n"
        f"小节：{section}\n"
        f"知识点：{'、'.join(knowledge_points[:6])}\n"
        f"精神维度：{'、'.join(selected_dimensions[:6])}\n"
        f"剧情节点：{'；'.join(scene_titles)}\n\n"
        "请在保留 6 个固定槽位 key 的前提下，生成一套真正属于这个剧情的称号包。"
        "输出 JSON，不要额外解释。\n\n"
        f"可参考的后端兜底版本：{fallback}"
    )


def _top_spirits(spirit_scores):
    ranked = sorted((spirit_scores or {}).items(), key=lambda pair: (-pair[1], pair[0]))
    return [item[0] for item in ranked[:2]]


def _match_slot(slot_key, actual_top_spirits, catalog):
    for item in catalog:
        if item["key"] != slot_key:
            continue
        expected = set(next(slot for slot in TITLE_SLOTS if slot["key"] == slot_key)["spiritRule"])
        if expected.issubset(actual_top_spirits):
            return item
    return None


def _decorate_slot(slot, top_spirits):
    base = next((item for item in TITLE_SLOTS if item["key"] == slot["key"]), None)
    return {
        "key": slot["key"],
        "title": slot["title"],
        "scienceRule": base["scienceRule"] if base else slot.get("scienceRule", ""),
        "spiritRule": base["spiritRule"] if base else slot.get("spiritRule", []),
        "summary": slot["summary"],
        "epilogue": slot["epilogue"],
        "topSpirits": top_spirits,
    }
