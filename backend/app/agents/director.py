from __future__ import annotations

from ..services.openai_agents_runtime import OpenAIAgentsStoryRuntime
from ..tools.validation_tools import validate_asset_plan, validate_publish_payload, validate_qa_payload, validate_story


class StoryDirectorAgent:
    def __init__(self, kb_service, publish_agent, qa_agent, asset_agent, memory_service, config):
        self.kb_service = kb_service
        self.publish_agent = publish_agent
        self.qa_agent = qa_agent
        self.asset_agent = asset_agent
        self.memory_service = memory_service
        self.runtime = OpenAIAgentsStoryRuntime(config, kb_service)

    def plan(self, payload: dict) -> dict:
        mode = payload.get("mode")
        if mode in {"qa", "generate_story", "rewrite_scene"}:
            return {"mode": mode}
        if payload.get("question") and not payload.get("knowledgePoints") and not payload.get("chapter"):
            return {"mode": "qa"}
        return {"mode": "generate_story"}

    def chat(self, payload: dict) -> dict:
        plan = self.plan(payload)
        teacher_id = payload.get("teacherId")
        payload = self.memory_service.apply_preferences(payload, teacher_id)
        if plan["mode"] == "qa":
            payload["qaStrategy"] = self._infer_qa_strategy(payload.get("question", ""))
            local_result = self.kb_service.retrieve_qa(payload)
            qa_payload = self.qa_agent.answer(payload, local_result)
            return {
                "mode": "qa",
                "plan": ["读取教师偏好", "判断问答策略", "本地教材与问答库检索", "必要时联网补充", "证据约束回答"],
                "toolCalls": ["memory_loader", "qa_local_retriever", "web_search_fallback", "qa_response_writer"],
                "result": validate_qa_payload(qa_payload),
            }

        result = self.runtime.generate_story(payload)
        self.memory_service.record_generation(teacher_id, payload, result["result"])
        result["result"] = validate_story(result["result"])
        return result

    def chat_stream(self, payload: dict, emit) -> dict:
        plan = self.plan(payload)
        teacher_id = payload.get("teacherId")
        payload = self.memory_service.apply_preferences(payload, teacher_id)
        if plan["mode"] == "qa":
            emit({"type": "status", "message": "正在检索本地教材与问答库"})
            payload["qaStrategy"] = self._infer_qa_strategy(payload.get("question", ""))
            local_result = self.kb_service.retrieve_qa(payload)
            if payload["qaStrategy"] in {"online_first", "hybrid"} or local_result.get("needsOnlineFallback"):
                emit({"type": "status", "message": "正在补充联网证据"})
            qa_payload = self.qa_agent.answer_stream(payload, local_result, emit)
            return {
                "mode": "qa",
                "plan": ["读取教师偏好", "判断问答策略", "本地教材与问答库检索", "必要时联网补充", "证据约束回答"],
                "toolCalls": ["memory_loader", "qa_local_retriever", "web_search_fallback", "qa_response_writer"],
                "result": validate_qa_payload(qa_payload),
            }

        result = self.runtime.generate_story(payload, on_progress=lambda item: emit({"type": "status", **item}))
        self.memory_service.record_generation(teacher_id, payload, result["result"])
        result["result"] = validate_story(result["result"])
        return result

    def regenerate_scene(self, story_payload: dict, scene_id: str, payload: dict) -> dict:
        story = self.runtime.rewrite_scene(story_payload, scene_id, payload)
        self.memory_service.record_scene_rewrite(payload.get("teacherId"), payload, story)
        validated_story = validate_story(story)
        mode_label = payload.get("rewriteModeLabel") or "强化教师追问"
        scope_note = self._build_rewrite_scope_note(payload)
        return {
            "mode": "rewrite_scene",
            "plan": ["读取当前剧本", "回查教材与案例证据", "分析改写意图", "局部重写目标节点", "自动复核结构完整性"],
            "toolCalls": ["story_context_loader", "textbook", "case", "scene_rewriter", "validation"],
            "rewriteSummary": {
                "mode": payload.get("rewriteMode", ""),
                "modeLabel": mode_label,
                "focus": self._build_rewrite_focus(mode_label, payload),
                "scopeNote": scope_note,
                "needsTeacherConfirmation": bool(validated_story.get("verification", {}).get("needsTeacherConfirmation")),
            },
            "result": validated_story,
        }

    def publish(self, story_payload: dict, classroom_ids, classroom_codes=None, fallback_id=None) -> dict:
        published = self.publish_agent.publish(
            story_payload,
            classroom_ids,
            classroom_codes=classroom_codes,
            fallback_id=fallback_id,
        )
        return validate_publish_payload(published)

    def plan_assets(self, draft_id, story_payload: dict, payload: dict) -> dict:
        gallery_result = self.kb_service.retrieve_gallery(payload)
        plan = self.asset_agent.plan(draft_id, story_payload, gallery_result, payload=payload)
        return validate_asset_plan(plan)

    def generate_image(self, payload: dict) -> dict:
        return self.asset_agent.generate(
            prompt=payload["prompt"],
            size=payload.get("size", "1024x1024"),
            n=payload.get("n", 1),
            extra=payload.get("extra"),
        )

    def _build_rewrite_scope_note(self, payload: dict) -> str:
        rewrite_mode = payload.get("rewriteMode")
        if rewrite_mode == "difficulty":
            return "仅调整题目区分度与难度表述，不改变剧情推进、节点类型和精神维度映射。"
        if rewrite_mode == "narrative_style":
            return "仅调整叙述风格与课堂语气，不改变知识判断点、题目结构和精神映射。"
        if rewrite_mode == "spirit_focus":
            return "仅强化指定精神维度，不改变知识问题难度、剧情主线和节点承担的教学目标。"
        return "优先加强教师追问、课堂停顿和引导语，但保持知识目标、节点类型和剧情顺序稳定。"

    def _build_rewrite_focus(self, mode_label: str, payload: dict) -> str:
        if payload.get("rewriteMode") == "difficulty":
            return f"{mode_label}，目标为 {payload.get('difficultyLevel') or '保持当前'}。"
        if payload.get("rewriteMode") == "narrative_style":
            return f"{mode_label}，目标风格为 {payload.get('styleTarget') or '保持当前'}。"
        if payload.get("rewriteMode") == "spirit_focus":
            return f"{mode_label}，重点维度为 {payload.get('rewriteDimension') or '保持当前'}。"
        return f"{mode_label}，重点优化课堂追问层次与教师引导节奏。"

    def _infer_qa_strategy(self, question: str) -> str:
        question = (question or "").lower()
        if any(keyword in question for keyword in ["最新", "最近", "官网", "api", "sdk", "tavily", "openai", "model", "版本"]):
            return "online_first"
        if any(keyword in question for keyword in ["是什么", "怎么用", "区别", "服务", "平台"]):
            return "hybrid"
        return "local_first"
