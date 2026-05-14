from __future__ import annotations

import json
import platform
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .llm_provider import DashScopeLLMService
from .knowledge_base import COMMON_PHYSICS_KNOWLEDGE_TERMS
from ..schemas import IntentAnalysis, RetrievalPlan, SceneRewritePlan, StoryDraft, StoryOutlinePlan
from ..schemas.story import StoryScene


PROJECT_ROOT = Path(__file__).resolve().parents[3]
LOCAL_AGENTS_SRC = PROJECT_ROOT / "openai-agents-python-main" / "src"

if str(LOCAL_AGENTS_SRC) not in sys.path:
    sys.path.insert(0, str(LOCAL_AGENTS_SRC))

AGENTS_IMPORT_ERROR: Optional[Exception] = None

try:
    from openai import AsyncOpenAI
    from agents import Agent, AgentOutputSchema, ModelSettings, OpenAIChatCompletionsModel, Runner, set_default_openai_api, set_tracing_disabled
except Exception as exc:  # pragma: no cover - import availability depends on env
    AGENTS_IMPORT_ERROR = exc
    AsyncOpenAI = None
    Agent = None
    AgentOutputSchema = None
    ModelSettings = None
    OpenAIChatCompletionsModel = None
    Runner = None
    set_default_openai_api = None
    set_tracing_disabled = None


class OpenAIAgentsStoryRuntime:
    def __init__(self, config, kb_service):
        self.config = config
        self.kb_service = kb_service
        self.llm_service = DashScopeLLMService(config)
        self._client = None
        self._model = None
        self._agent_model_settings = None

        self.available = (
            AGENTS_IMPORT_ERROR is None
            and sys.version_info >= (3, 10)
            and self.llm_service.enabled
        )
        self.import_error = AGENTS_IMPORT_ERROR

        if self.available:
            self._client = AsyncOpenAI(
                api_key=self.llm_service.api_key,
                base_url=self.llm_service.base_url,
                timeout=self.llm_service.timeout,
            )
            self._model = OpenAIChatCompletionsModel(
                model=self.llm_service.model,
                openai_client=self._client,
            )
            self._agent_model_settings = ModelSettings(
                temperature=0.2,
                extra_body={"enable_thinking": self.llm_service.enable_thinking},
            )
            set_default_openai_api("chat_completions")
            set_tracing_disabled(True)

    def generate_story(self, payload: Dict[str, Any], on_progress=None) -> Dict[str, Any]:
        if not self.available:
            raise RuntimeError(self._runtime_unavailable_message())

        try:
            self._emit_progress(on_progress, "template", "正在匹配结构模板")
            template_bundle = self.kb_service.resolve_story_template(payload.get("theme", ""))
            template = template_bundle["template"]

            self._emit_progress(on_progress, "intent", "正在解析教师意图")
            intent = self._run_agent(self._build_intent_agent(), self._build_story_request_prompt(payload))
            self._emit_progress(on_progress, "retrieval_plan", "正在规划知识检索路径")
            retrieval_plan = self._run_agent(
                self._build_retrieval_planner_agent(),
                self._build_retrieval_plan_prompt(payload, intent, template_bundle),
            )
            self._emit_progress(on_progress, "retrieval", "正在检索教材与案例知识")
            retrieval_result, retrieval_trace = self._execute_story_retrieval_plan(payload, retrieval_plan, template_bundle)
            self._emit_progress(on_progress, "outline", "正在生成剧情骨架")
            outline = self._run_agent(
                self._build_outline_agent(),
                self._build_outline_prompt(payload, intent, retrieval_plan, retrieval_result, template_bundle),
            )
            self._emit_progress(on_progress, "scene_writer", "正在写作剧本节点")
            story = self._run_agent(
                self._build_scene_writer_agent(),
                self._build_scene_writer_prompt(payload, intent, retrieval_plan, retrieval_result, outline, template_bundle),
            )

            self._emit_progress(on_progress, "validation", "正在校验知识覆盖与结构完整性")
            story_payload = self._finalize_story_payload(
                story=story,
                payload=payload,
                intent=intent,
                retrieval_plan=retrieval_plan,
                retrieval_result=retrieval_result,
                retrieval_trace=retrieval_trace,
                outline=outline,
                template_bundle=template_bundle,
            )
            validated_story = StoryDraft.model_validate(story_payload).model_dump(by_alias=True)
            outline_payload = self._build_outline_response(outline, retrieval_result)
            return {
                "mode": "generate_story",
                "plan": [
                    "理解教师意图",
                    "规划检索路径",
                    "执行本地知识检索",
                    "生成剧情骨架",
                    "按知识点与精神维度逐幕生成",
                    "自动校验",
                ],
                "toolCalls": list(dict.fromkeys(item["domain"] for item in retrieval_trace if item.get("domain"))),
                "skillRuns": self._build_skill_runs(intent, retrieval_plan, retrieval_trace, outline_payload, validated_story),
                "outline": outline_payload,
                "result": validated_story,
            }
        except Exception as exc:
            raise RuntimeError(f"OpenAI Agents SDK 剧本生成失败：{exc}") from exc

    def _emit_progress(self, on_progress, stage: str, message: str):
        if callable(on_progress):
            on_progress({"stage": stage, "message": message})

    def refresh_verification(self, story_payload: Dict[str, Any]) -> Dict[str, Any]:
        if not isinstance(story_payload, dict):
            return story_payload
        refreshed_story = json.loads(json.dumps(story_payload, ensure_ascii=False))
        payload = {
            "subject": refreshed_story.get("subject"),
            "textbookVersion": refreshed_story.get("textbookVersion"),
            "textbookVolume": refreshed_story.get("textbookVolume"),
            "chapter": refreshed_story.get("chapter"),
            "section": refreshed_story.get("section"),
            "chapterPath": refreshed_story.get("chapterPath"),
            "sectionPath": refreshed_story.get("sectionPath"),
            "knowledgePath": refreshed_story.get("knowledgePath"),
            "knowledgePoints": refreshed_story.get("knowledgePoints", []),
            "selectedDimensions": refreshed_story.get("selectedDimensions", []),
            "theme": refreshed_story.get("theme"),
        }
        refreshed_story["verification"] = self._build_quality_report(
            story_payload=refreshed_story,
            payload=payload,
            retrieval_trace=[],
            source_template=refreshed_story.get("sourceTemplate", ""),
            intent=None,
            retrieval_plan=None,
        )
        return refreshed_story

    def rewrite_scene(self, story_payload: Dict[str, Any], scene_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        if not self.available:
            raise RuntimeError(self._runtime_unavailable_message())

        try:
            target_scene, prev_scene, next_scene = self._locate_scene(story_payload, scene_id)
            retrieval_result, retrieval_trace = self._execute_scene_retrieval_plan(story_payload)
            rewrite_plan = self._run_agent(
                self._build_scene_rewrite_planner_agent(),
                self._build_scene_rewrite_plan_prompt(payload, story_payload, target_scene, prev_scene, next_scene),
            )
            rewritten_scene = self._run_agent(
                self._build_scene_rewriter_agent(),
                self._build_scene_rewrite_prompt(
                    payload=payload,
                    story_payload=story_payload,
                    target_scene=target_scene,
                    prev_scene=prev_scene,
                    next_scene=next_scene,
                    retrieval_result=retrieval_result,
                    rewrite_plan=rewrite_plan,
                ),
            )
            if self._scene_content_signature(rewritten_scene.model_dump(by_alias=True)) == self._scene_content_signature(target_scene):
                rewritten_scene = self._run_agent(
                    self._build_scene_rewriter_agent(),
                    self._build_scene_rewrite_prompt(
                        payload=payload,
                        story_payload=story_payload,
                        target_scene=target_scene,
                        prev_scene=prev_scene,
                        next_scene=next_scene,
                        retrieval_result=retrieval_result,
                        rewrite_plan=rewrite_plan,
                        force_difference=True,
                    ),
                )

            updated_story = json.loads(json.dumps(story_payload, ensure_ascii=False))
            updated_story["scenes"] = [
                rewritten_scene.model_dump(by_alias=True) if scene.get("id") == scene_id else scene
                for scene in updated_story.get("scenes", [])
            ]
            notes = list(updated_story.get("teacherNotes", []))
            notes.append(f"局部改写：{rewrite_plan.rewrite_focus}")
            if payload.get("rewriteModeLabel"):
                notes.append(f"改写模式：{payload['rewriteModeLabel']}")
            if payload.get("rewriteDimension"):
                notes.append(f"聚焦维度：{payload['rewriteDimension']}")
            deduped_notes: List[str] = []
            seen_notes = set()
            for note in reversed(notes):
                normalized = self._normalize_text(note)
                if not normalized or normalized in seen_notes:
                    continue
                seen_notes.add(normalized)
                deduped_notes.append(note)
            updated_story["teacherNotes"] = list(reversed(deduped_notes[:6]))
            updated_story["verification"] = self._build_quality_report(
                updated_story,
                story_payload,
                retrieval_trace,
                story_payload.get("sourceTemplate"),
            )
            return StoryDraft.model_validate(updated_story).model_dump(by_alias=True)
        except Exception as exc:
            raise RuntimeError(f"OpenAI Agents SDK 单幕改写失败：{exc}") from exc

    def _runtime_unavailable_message(self) -> str:
        reason = []
        if AGENTS_IMPORT_ERROR is not None:
            reason.append(f"SDK 导入失败：{AGENTS_IMPORT_ERROR}")
        if sys.version_info < (3, 10):
            reason.append(f"当前 Python 版本为 {sys.version.split()[0]}，低于 3.10")
        if not self.llm_service.enabled:
            reason.append("未配置 DASHSCOPE_API_KEY 或 DASHSCOPE_BASE_URL")
        detail = "；".join(reason) if reason else "运行条件未满足"
        return f"OpenAI Agents Runtime 未启用：{detail}"

    def _build_intent_agent(self):
        return Agent(
            name="TeacherIntentParser",
            instructions=(
                "你是教师端教学叙事主 Agent 的意图解析器。"
                "请根据教师输入判断当前任务模式、真实目标、重点知识点、重点精神维度、是否需要模板/教材/案例支持。"
                "如果教师请求更接近学生端案例卡片，请识别为单人物/单团队视角案例生成，而不是多分支系统设计。"
                "输出必须严格符合结构化 schema，不要输出额外解释。"
            ),
            model=self._model,
            model_settings=self._agent_model_settings,
            output_type=AgentOutputSchema(IntentAnalysis, strict_json_schema=False),
        )

    def _build_retrieval_planner_agent(self):
        return Agent(
            name="RetrievalPlanner",
            instructions=(
                "你负责为教学叙事生成任务规划最小但完整的检索路径。"
                "优先本地教材、本地案例、本地模板；只有与剧情展示相关时才加入 gallery。"
                "如果当前目标是生成某张案例卡片及其剧情，要优先检索与该人物/团队、知识点和历史情境直接相关的内容。"
                "请根据教师目标与意图，输出检索领域顺序、关键词和聚焦点。"
            ),
            model=self._model,
            model_settings=self._agent_model_settings,
            output_type=AgentOutputSchema(RetrievalPlan, strict_json_schema=False),
        )

    def _build_outline_agent(self):
        return Agent(
            name="OutlineAgent",
            instructions=(
                "你负责生成剧情骨架。"
                "必须参考模板结构，但不能机械照抄。"
                "输出的每一幕都要明确：幕标题、节点类型、知识目标、精神维度目标、证据聚焦点。"
                "剧情骨架要服务于高中课堂教学，而不是小说叙事。"
                "必须遵守以下通用高质量叙事规则："
                "1. 开场先建立主视角、任务背景、历史压力，且前两幕都要保持所选人物或团队视角稳定；"
                "2. 科学抉择来自真实工程矛盾，而不是课后题换皮；"
                "3. 精神抉择来自真实处境与代价权衡，而不是抽象喊口号；"
                "4. 中段要交替推进知识学习与价值判断；"
                "5. 后段必须有结果反馈、阶段性高潮或复盘收束；"
                "6. 每幕都要给出具体证据抓手，如时间、地点、人物关系、参数、设备或任务目标。"
                "7. 视角层级必须合理，可选择科学家本人、团队核心成员或青年成员，但不要无依据地强行切成某一种。"
            ),
            model=self._model,
            model_settings=self._agent_model_settings,
            output_type=AgentOutputSchema(StoryOutlinePlan, strict_json_schema=False),
        )

    def _build_scene_writer_agent(self):
        return Agent(
            name="SceneWriterAgent",
            instructions=(
                "你负责根据教师目标、教材证据、案例证据和剧情骨架，生成完整结构化剧本。"
                "要求："
                "1. 必须沿用已有的 StoryDraft JSON 结构。"
                "2. 每个科学节点都要围绕明确知识点出题，并至少有 1 个正确选项。"
                "3. 每个精神节点都要给出精神维度分值。"
                "4. 语言风格要适合高中课堂，既有情境感，也能服务教师讲解。"
                "5. 不要虚构脱离证据的关键史实。"
                "6. 当前场景内容必须体现本次教师的自由约束。"
                "7. 主视角必须稳定，让学生清楚自己当前在跟随谁的视角、在替谁承担任务；"
                "8. 科学节点必须同时出现物理知识点、工程约束和选择后果，不能只剩计算题。"
                "9. 精神节点必须写出任务压力、权衡成本和行动后果，不能直接把精神标签当题目答案。"
                "10. 全剧必须有节奏闭环：开场建任务，中段推进抉择，后段出现结果反馈或复盘，总结可回流课堂。"
                "11. 每幕叙事至少包含一类历史或工程细节：时间、地点、人物关系、参数、设备、任务指标中的至少一种。"
                "12. 如果学生端已经完成角色或团队选择，剧情默认承接该状态，不必重复写“你已加入某团队”，但要保持视角一致。"
                "13. 卡片信息必须和剧情一致：卡片标题、简介、精神标签不能与剧情主视角和核心精神冲突。"
                "14. 不要默认把学生写成该科学家本人；如果证据不足，优先写成该团队中的核心成员或青年成员视角。"
                "15. 精神节点的题干必须是'你现在怎么做'、'你会如何处理'、'你会做什么决策'这类行动选择，不要写成'你认为什么精神最重要'。"
                "16. 精神节点的每个选项都要是可执行行动，且至少两个选项都要看起来合理，只是代价、风险或价值侧重点不同。"
                "17. 所有选项文案都要像真实会议、技术讨论或现场决策中的说法，少用题库式、总结式、教条式语言。"
                "18. 优先使用“先…再…/ 我建议…/ 不如…/ 先把…压下来/ 先按…推进”这类真实工程表达，让人物像在说话，而不是在答题。"
                "19. 教师选中的每个知识点都必须在多幕剧情里被点明、使用或追问；如果全剧不少于4幕，则每个知识点至少命中2幕。"
                "20. 知识点覆盖不能只靠隐含语义，必须在叙事、题干、解析、选项结果中出现该知识点原词、教材原表述或其高度贴近的显式说法。"
                "21. 输出前先逐个自检知识点覆盖：确认每个知识点至少落到规定幕数；如果某一幕承担覆盖任务，就要把知识点明确写进该幕文本，而不是只在作者脑中默认。"
            ),
            model=self._model,
            model_settings=self._agent_model_settings,
            output_type=AgentOutputSchema(StoryDraft, strict_json_schema=False),
        )

    def _build_scene_rewrite_planner_agent(self):
        return Agent(
            name="SceneRewritePlanner",
            instructions=(
                "你负责分析教师对单幕改写的意图。"
                "请明确本次改写最应保留什么、最应调整什么，以及改写重点。"
            ),
            model=self._model,
            model_settings=self._agent_model_settings,
            output_type=AgentOutputSchema(SceneRewritePlan, strict_json_schema=False),
        )

    def _build_scene_rewriter_agent(self):
        return Agent(
            name="SceneRewriter",
            instructions=(
                "你负责只重写指定场景。"
                "必须保留 scene id、chapter、sceneLabel、challenge.type。"
                "要结合教材或案例证据强化当前节点，但不能破坏整剧结构。"
            ),
            model=self._model,
            model_settings=self._agent_model_settings,
            output_type=AgentOutputSchema(StoryScene, strict_json_schema=False),
        )

    def _run_agent(self, agent, prompt: str):
        result = Runner.run_sync(agent, prompt)
        return result.final_output

    def _build_story_request_prompt(self, payload: Dict[str, Any]) -> str:
        return json.dumps(
            {
                "mode": payload.get("mode", "generate_story"),
                "subject": payload.get("subject"),
                "textbookVersion": payload.get("textbookVersion"),
                "chapter": payload.get("chapter"),
                "section": payload.get("section"),
                "knowledgePoints": payload.get("knowledgePoints", []),
                "selectedDimensions": payload.get("selectedDimensions", []),
                "theme": payload.get("theme"),
                "team": payload.get("team"),
                "scientist": payload.get("scientist"),
                "requirements": payload.get("requirements", ""),
                "userPrompt": payload.get("userPrompt", ""),
            },
            ensure_ascii=False,
            indent=2,
        )

    def _build_retrieval_plan_prompt(self, payload: Dict[str, Any], intent: IntentAnalysis, template_bundle: Dict[str, Any]) -> str:
        return (
            "教师请求：\n"
            f"{self._build_story_request_prompt(payload)}\n\n"
            "意图解析：\n"
            f"{intent.model_dump_json(by_alias=True, indent=2)}\n\n"
            "模板摘要：\n"
            f"{json.dumps({'path': template_bundle['path'], 'scientist': template_bundle['template'].get('scientist'), 'scene_count': len(template_bundle['template'].get('scenes', [])), 'strategy': template_bundle.get('strategy'), 'caseThemeMatched': template_bundle.get('caseThemeMatched'), 'resolvedCaseTheme': template_bundle.get('resolvedCaseTheme')}, ensure_ascii=False, indent=2)}"
        )

    def _build_outline_prompt(
        self,
        payload: Dict[str, Any],
        intent: IntentAnalysis,
        retrieval_plan: RetrievalPlan,
        retrieval_result: Dict[str, Any],
        template_bundle: Dict[str, Any],
    ) -> str:
        template = template_bundle["template"]
        template_scenes = [
            {
                "id": scene.get("id"),
                "chapter": scene.get("chapter"),
                "title": scene.get("title"),
                "sceneLabel": scene.get("sceneLabel"),
                "challengeType": scene.get("challenge", {}).get("type"),
            }
            for scene in template.get("scenes", [])
        ]
        return (
            "教师请求：\n"
            f"{self._build_story_request_prompt(payload)}\n\n"
            "生成策略：\n"
            f"{json.dumps(self._build_generation_strategy(template_bundle, retrieval_result.get('case', {})), ensure_ascii=False, indent=2)}\n\n"
            "通用高质量叙事规则：\n"
            f"{self._build_story_quality_rules()}\n\n"
            "意图解析：\n"
            f"{intent.model_dump_json(by_alias=True, indent=2)}\n\n"
            "检索规划：\n"
            f"{retrieval_plan.model_dump_json(by_alias=True, indent=2)}\n\n"
            "模板骨架：\n"
            f"{json.dumps(template_scenes, ensure_ascii=False, indent=2)}\n\n"
            "教材摘要：\n"
            f"{retrieval_result.get('textbook', {}).get('knowledgeSummary', '')}\n\n"
            "案例摘要：\n"
            f"{retrieval_result.get('case', {}).get('spiritContext', '')}"
        )

    def _build_scene_writer_prompt(
        self,
        payload: Dict[str, Any],
        intent: IntentAnalysis,
        retrieval_plan: RetrievalPlan,
        retrieval_result: Dict[str, Any],
        outline: StoryOutlinePlan,
        template_bundle: Dict[str, Any],
    ) -> str:
        template = template_bundle["template"]
        case_result = retrieval_result.get("case", {})
        scientist = self._resolve_story_scientist(payload, template_bundle, case_result)
        card = self._build_story_card(template_bundle, payload, retrieval_result)
        roles = self._resolve_story_roles(template_bundle, payload, case_result)
        objectives = self._resolve_story_objectives(template_bundle, payload, case_result)
        template_scene_count = len(template.get("scenes", []))
        outline_scene_count = len(getattr(outline, "scenes", []) or [])
        estimated_scene_count = outline_scene_count or template_scene_count
        required_scene_hits = 2 if estimated_scene_count >= 4 else 1
        coverage_contract = [
            {
                "knowledgePoint": point,
                "minimumSceneHits": required_scene_hits,
                "instruction": "请在至少这么多幕里显式写出该知识点或教材原表述，不要只做语义旁带。",
            }
            for point in (payload.get("knowledgePoints") or [])
        ]
        scaffold = {
            "id": f"draft-{payload.get('theme', 'story')}",
            "title": outline.title,
            "theme": payload.get("theme") or template.get("theme"),
            "subject": payload.get("subject", template.get("subject", "物理")),
            "textbookVersion": payload.get("textbookVersion", ""),
            "chapter": payload.get("chapter", ""),
            "section": payload.get("section", ""),
            "knowledgePoints": payload.get("knowledgePoints", []),
            "selectedDimensions": payload.get("selectedDimensions", []),
            "scientist": scientist,
            "card": card,
            "roles": roles,
            "objectives": objectives,
            "synopsis": outline.synopsis,
            "sourceTemplate": template_bundle["path"],
            "generationStrategy": self._build_generation_strategy(template_bundle, case_result),
        }
        return (
            "请生成完整 StoryDraft JSON。\n\n"
            "教师请求：\n"
            f"{self._build_story_request_prompt(payload)}\n\n"
            "知识点覆盖硬约束：\n"
            f"{json.dumps({'estimatedSceneCount': estimated_scene_count, 'minimumSceneHitsPerKnowledgePoint': required_scene_hits, 'coverageContract': coverage_contract}, ensure_ascii=False, indent=2)}\n\n"
            "额外要求：\n"
            "1. 不要把知识点只藏在作者意图里，至少要在叙事、题干、解析、选项结果中的两个位置显式落字。\n"
            "2. 若知识点来自教材标题，如“怎样描述速度变化的快慢”，请直接写出这句话，或写出与教材几乎等价的明确表达，如“用加速度描述速度变化的快慢”。\n"
            "3. 生成前先在脑中逐项核对 coverageContract，再输出最终 JSON。\n\n"
            "生成策略：\n"
            f"{json.dumps(self._build_generation_strategy(template_bundle, case_result), ensure_ascii=False, indent=2)}\n\n"
            "通用高质量叙事规则：\n"
            f"{self._build_story_quality_rules()}\n\n"
            "意图解析：\n"
            f"{intent.model_dump_json(by_alias=True, indent=2)}\n\n"
            "检索规划：\n"
            f"{retrieval_plan.model_dump_json(by_alias=True, indent=2)}\n\n"
            "教材摘要：\n"
            f"{retrieval_result.get('textbook', {}).get('knowledgeSummary', '')}\n\n"
            "案例摘要：\n"
            f"{retrieval_result.get('case', {}).get('spiritContext', '')}\n\n"
            "图库摘要：\n"
            f"{retrieval_result.get('gallery', {}).get('referenceSummary', '')}\n\n"
            "剧情骨架：\n"
            f"{outline.model_dump_json(by_alias=True, indent=2)}\n\n"
            "模板角色与目标：\n"
            f"{json.dumps(scaffold, ensure_ascii=False, indent=2)}"
        )

    def _build_scene_rewrite_plan_prompt(
        self,
        payload: Dict[str, Any],
        story_payload: Dict[str, Any],
        target_scene: Dict[str, Any],
        prev_scene: Optional[Dict[str, Any]],
        next_scene: Optional[Dict[str, Any]],
    ) -> str:
        return json.dumps(
            {
                "requirements": payload.get("requirements", ""),
                "userPrompt": payload.get("userPrompt", ""),
                "storyTitle": story_payload.get("title"),
                "knowledgePoints": story_payload.get("knowledgePoints", []),
                "selectedDimensions": story_payload.get("selectedDimensions", []),
                "rewriteMode": payload.get("rewriteMode", ""),
                "rewriteModeLabel": payload.get("rewriteModeLabel", ""),
                "rewriteDimension": payload.get("rewriteDimension", ""),
                "difficultyLevel": payload.get("difficultyLevel", ""),
                "styleTarget": payload.get("styleTarget", ""),
                "targetScene": target_scene,
                "prevScene": prev_scene,
                "nextScene": next_scene,
            },
            ensure_ascii=False,
            indent=2,
        )

    def _build_scene_rewrite_prompt(
        self,
        payload: Dict[str, Any],
        story_payload: Dict[str, Any],
        target_scene: Dict[str, Any],
        prev_scene: Optional[Dict[str, Any]],
        next_scene: Optional[Dict[str, Any]],
        retrieval_result: Dict[str, Any],
        rewrite_plan: SceneRewritePlan,
        force_difference: bool = False,
    ) -> str:
        difference_note = (
            "这次输出必须让教师肉眼可见地看出变化。至少改写 narrative、challenge.prompt、challenge.explanation 中的两项，"
            "并调整至少一个选项的表述或结果说明；但 scene id、chapter、sceneLabel、challenge.type 不能变。\n\n"
            if force_difference
            else ""
        )
        return (
            "只重写当前节点，并输出完整 StoryScene JSON。\n\n"
            f"{difference_note}"
            "改写请求：\n"
            f"{json.dumps({'requirements': payload.get('requirements', ''), 'userPrompt': payload.get('userPrompt', ''), 'rewriteMode': payload.get('rewriteMode', ''), 'rewriteModeLabel': payload.get('rewriteModeLabel', ''), 'rewriteDimension': payload.get('rewriteDimension', ''), 'difficultyLevel': payload.get('difficultyLevel', ''), 'styleTarget': payload.get('styleTarget', '')}, ensure_ascii=False, indent=2)}\n\n"
            "改写边界：\n"
            f"{self._build_rewrite_scope_note(payload)}\n\n"
            "改写规划：\n"
            f"{rewrite_plan.model_dump_json(by_alias=True, indent=2)}\n\n"
            "整剧上下文：\n"
            f"{json.dumps({'title': story_payload.get('title'), 'theme': story_payload.get('theme'), 'knowledgePoints': story_payload.get('knowledgePoints', []), 'selectedDimensions': story_payload.get('selectedDimensions', [])}, ensure_ascii=False, indent=2)}\n\n"
            "前一幕：\n"
            f"{json.dumps(prev_scene or {}, ensure_ascii=False, indent=2)}\n\n"
            "当前幕：\n"
            f"{json.dumps(target_scene, ensure_ascii=False, indent=2)}\n\n"
            "后一幕：\n"
            f"{json.dumps(next_scene or {}, ensure_ascii=False, indent=2)}\n\n"
            "教材摘要：\n"
            f"{retrieval_result.get('textbook', {}).get('knowledgeSummary', '')}\n\n"
            "案例摘要：\n"
            f"{retrieval_result.get('case', {}).get('spiritContext', '')}"
        )

    def _execute_story_retrieval_plan(
        self,
        payload: Dict[str, Any],
        retrieval_plan: RetrievalPlan,
        template_bundle: Dict[str, Any],
    ) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
        domains = retrieval_plan.domains or ["textbook", "case", "template"]
        retrieval_payload = self._build_retrieval_payload(payload, retrieval_plan)
        results: Dict[str, Any] = {"template": template_bundle}
        trace: List[Dict[str, Any]] = []

        for domain in domains:
            if domain == "textbook":
                result = self.kb_service.retrieve_textbook(retrieval_payload)
                results["textbook"] = result
                trace.extend(self._trace_from_result("textbook", result))
            elif domain == "case":
                result = self.kb_service.retrieve_case(retrieval_payload)
                results["case"] = result
                trace.extend(self._trace_from_result("case", result))
            elif domain == "gallery":
                result = self.kb_service.retrieve_gallery(retrieval_payload)
                results["gallery"] = result
                trace.extend(self._trace_from_result("gallery", result))
            elif domain == "qa_local":
                result = self.kb_service.retrieve_qa({"question": payload.get("userPrompt") or payload.get("requirements") or payload.get("theme", "")})
                results["qa_local"] = result
                trace.extend(self._trace_from_result("qa_local", result))
            elif domain == "template":
                trace.append({"step": "template_resolve", "domain": "template", "path": template_bundle["path"], "note": "已锁定模板结构锚点"})

        if "textbook" not in results:
            results["textbook"] = self.kb_service.retrieve_textbook(retrieval_payload)
            trace.extend(self._trace_from_result("textbook", results["textbook"]))
        if "case" not in results:
            results["case"] = self.kb_service.retrieve_case(retrieval_payload)
            trace.extend(self._trace_from_result("case", results["case"]))
        return results, self._dedupe_trace(trace)

    def _execute_scene_retrieval_plan(self, story_payload: Dict[str, Any]) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
        payload = {
            "textbookVersion": story_payload.get("textbookVersion"),
            "chapter": story_payload.get("chapter"),
            "section": story_payload.get("section"),
            "knowledgePoints": story_payload.get("knowledgePoints", []),
            "theme": story_payload.get("theme"),
        }
        textbook = self.kb_service.retrieve_textbook(payload)
        case = self.kb_service.retrieve_case(payload)
        trace = self._dedupe_trace(self._trace_from_result("textbook", textbook) + self._trace_from_result("case", case))
        return {"textbook": textbook, "case": case}, trace

    def _finalize_story_payload(
        self,
        story: StoryDraft,
        payload: Dict[str, Any],
        intent: IntentAnalysis,
        retrieval_plan: RetrievalPlan,
        retrieval_result: Dict[str, Any],
        retrieval_trace: List[Dict[str, Any]],
        outline: StoryOutlinePlan,
        template_bundle: Dict[str, Any],
    ) -> Dict[str, Any]:
        template = template_bundle["template"]
        story_payload = story.model_dump(by_alias=True)
        story_payload["id"] = story_payload.get("id") or f"draft-{payload.get('theme', 'story')}"
        case_result = retrieval_result.get("case", {})
        story_payload["theme"] = payload.get("theme") or story_payload.get("theme") or template.get("theme", "通用科学家与工程主题")
        story_payload["subject"] = payload.get("subject", story_payload.get("subject") or template.get("subject", "物理"))
        story_payload["scientist"] = story_payload.get("scientist") or self._resolve_story_scientist(payload, template_bundle, case_result)
        story_payload["card"] = story_payload.get("card") or self._build_story_card(template_bundle, payload, retrieval_result)
        story_payload["textbookVersion"] = payload.get("textbookVersion", story_payload.get("textbookVersion", ""))
        story_payload["textbookVolume"] = payload.get("textbookVolume", story_payload.get("textbookVolume", ""))
        story_payload["chapter"] = payload.get("chapter", story_payload.get("chapter", ""))
        story_payload["section"] = payload.get("section", story_payload.get("section", ""))
        story_payload["chapterPath"] = payload.get("chapterPath", story_payload.get("chapterPath", ""))
        story_payload["sectionPath"] = payload.get("sectionPath", story_payload.get("sectionPath", ""))
        story_payload["knowledgePath"] = payload.get("knowledgePath", story_payload.get("knowledgePath", ""))
        story_payload["knowledgePoints"] = payload.get("knowledgePoints", story_payload.get("knowledgePoints", []))
        story_payload["selectedDimensions"] = payload.get("selectedDimensions") or story_payload.get("selectedDimensions", [])
        story_payload["roles"] = self._resolve_story_roles(template_bundle, payload, case_result)
        story_payload["objectives"] = self._resolve_story_objectives(template_bundle, payload, case_result)
        story_payload["synopsis"] = outline.synopsis or template.get("synopsis", "")
        story_payload["sourceTemplate"] = template_bundle["path"]
        story_payload["knowledgeSummary"] = retrieval_result.get("textbook", {}).get("knowledgeSummary")
        story_payload["caseSummary"] = case_result.get("spiritContext")
        story_payload["generationStrategy"] = self._build_generation_strategy(template_bundle, case_result)
        story_payload["teacherNotes"] = self._build_teacher_notes(
            payload,
            retrieval_result.get("textbook", {}),
            case_result,
            outline.teacher_notes,
            template_bundle,
        )
        story_payload["verification"] = self._build_quality_report(
            story_payload=story_payload,
            payload=payload,
            retrieval_trace=retrieval_trace,
            source_template=template_bundle["path"],
            intent=intent,
            retrieval_plan=retrieval_plan,
        )
        return story_payload

    def _build_story_card(self, template_bundle: Dict[str, Any], payload: Dict[str, Any], retrieval_result: Dict[str, Any]) -> Dict[str, Any]:
        template = template_bundle["template"]
        scientist = template.get("scientist", "")
        roles = template.get("roles", []) or []
        selected = None
        case_result = retrieval_result.get("case", {})
        strategy = self._build_generation_strategy(template_bundle, case_result)
        default_name = self._resolve_story_scientist(payload, template_bundle, case_result)
        candidate_keys = [
            payload.get("team"),
            payload.get("scientist"),
            payload.get("theme"),
            default_name,
            scientist,
        ]
        normalized_candidates = [self._normalize_text(item) for item in candidate_keys if item]
        for role in roles:
            role_name = role.get("name", "")
            normalized_name = self._normalize_text(role_name)
            normalized_core = normalized_name.replace("团队", "").replace("总体组", "")
            if any(
                candidate == normalized_name
                or (normalized_core and candidate == normalized_core)
                or candidate in normalized_name
                or (normalized_core and candidate in normalized_core)
                for candidate in normalized_candidates
            ):
                selected = role
                break
        if not selected and roles and template_bundle.get("strategy") != "generic_science":
            selected = next((role for role in roles if role.get("name") == scientist), roles[0])

        selected = selected or {
            "name": default_name or payload.get("theme") or "默认团队",
            "intro": self._build_generic_card_intro(payload, strategy["caseEnhanced"]) or template.get("synopsis", ""),
            "tags": payload.get("selectedDimensions", []),
        }
        avatar_subject = selected.get("name", default_name or scientist or "团队")
        if strategy["caseEnhanced"]:
            avatar_prompt = f"{avatar_subject}，学生端案例卡封面插图，可为人物肖像或团队主题视觉，纪实、清晰、庄重。"
        else:
            avatar_prompt = f"{avatar_subject}，学生端案例卡封面插图，以教材知识主题和科学探索场景为主，可用团队群像或实验/工程环境，纪实、清晰、庄重。"
        return {
            "id": self._slugify(selected.get("name") or default_name or scientist or payload.get("theme") or "story-card"),
            "name": selected.get("name", default_name or scientist or payload.get("theme") or "默认团队"),
            "intro": selected.get("intro") or self._build_generic_card_intro(payload, strategy["caseEnhanced"]) or template.get("synopsis", ""),
            "tags": selected.get("tags") or payload.get("selectedDimensions", []),
            "avatarPrompt": avatar_prompt,
        }

    def _build_teacher_notes(
        self,
        payload: Dict[str, Any],
        textbook_result: Dict[str, Any],
        case_result: Dict[str, Any],
        outline_notes: Optional[List[str]],
        template_bundle: Optional[Dict[str, Any]] = None,
    ) -> List[str]:
        notes: List[str] = []
        if textbook_result.get("knowledgeSummary"):
            notes.append(f"教材依据：{textbook_result['knowledgeSummary']}")
        if case_result.get("spiritContext"):
            notes.append(f"案例依据：{case_result['spiritContext']}")
        elif template_bundle and template_bundle.get("strategy") == "generic_science":
            notes.append("案例增强：当前未命中本地案例，已按教材知识线与通用科学家/工程主题策略生成。")
        if payload.get("requirements"):
            notes.append(f"结构化要求：{payload['requirements']}")
        if payload.get("userPrompt"):
            notes.append(f"教师对话输入：{payload['userPrompt']}")
        for item in outline_notes or []:
            if item and item not in notes:
                notes.append(item)
        return notes[:6]

    def _build_generation_strategy(self, template_bundle: Dict[str, Any], case_result: Dict[str, Any]) -> Dict[str, Any]:
        case_enhanced = bool(template_bundle.get("caseThemeMatched") and case_result.get("matchedPaths"))
        if template_bundle.get("strategy") == "generic_science":
            strategy_label = "通用科学家/工程主题生成"
            primary_source = "教材知识线"
            case_usage = "仅在命中本地案例时作为增强参考；未命中时禁止借用东方红或其他特定案例人物细节。"
        else:
            strategy_label = "案例增强生成"
            primary_source = "教材知识线 + 本地案例"
            case_usage = "可结合命中的本地案例做人物、任务与历史语境增强。"
        return {
            "strategy": template_bundle.get("strategy"),
            "label": strategy_label,
            "templatePath": template_bundle.get("path"),
            "caseThemeMatched": bool(template_bundle.get("caseThemeMatched")),
            "caseEnhanced": case_enhanced,
            "resolvedCaseTheme": template_bundle.get("resolvedCaseTheme", ""),
            "primarySource": primary_source,
            "caseUsage": case_usage,
        }

    def _resolve_story_scientist(self, payload: Dict[str, Any], template_bundle: Dict[str, Any], case_result: Dict[str, Any]) -> str:
        template = template_bundle["template"]
        direct_value = payload.get("scientist") or payload.get("team")
        if direct_value:
            return direct_value
        if template_bundle.get("strategy") != "generic_science":
            return template.get("scientist", "") or payload.get("theme") or "核心攻关团队"
        if case_result.get("matchedPaths") and template_bundle.get("resolvedCaseTheme"):
            return payload.get("theme") or template_bundle.get("resolvedCaseTheme") or template.get("scientist", "") or "核心攻关团队"
        return payload.get("theme") or template.get("scientist", "") or "核心攻关团队"

    def _resolve_story_roles(self, template_bundle: Dict[str, Any], payload: Dict[str, Any], case_result: Dict[str, Any]) -> List[Dict[str, Any]]:
        template = template_bundle["template"]
        if template_bundle.get("strategy") != "generic_science":
            return template.get("roles", [])
        if case_result.get("matchedPaths") and template_bundle.get("caseThemeMatched"):
            return template.get("roles", [])
        return template.get("roles", [])

    def _resolve_story_objectives(self, template_bundle: Dict[str, Any], payload: Dict[str, Any], case_result: Dict[str, Any]) -> List[str]:
        template = template_bundle["template"]
        if template_bundle.get("strategy") != "generic_science":
            return template.get("objectives", [])
        knowledge_points = payload.get("knowledgePoints") or []
        dimensions = payload.get("selectedDimensions") or []
        objectives: List[str] = []
        if knowledge_points:
            objectives.append(f"围绕所选知识点建立剧情主线：{'、'.join(knowledge_points[:4])}")
        if dimensions:
            objectives.append(f"通过行动抉择体现重点科学家精神：{'、'.join(dimensions[:4])}")
        if payload.get("theme"):
            objectives.append(f"围绕主题“{payload['theme']}”组织科学探索与工程任务情境")
        return objectives or template.get("objectives", [])

    def _build_generic_card_intro(self, payload: Dict[str, Any], case_enhanced: bool) -> str:
        theme = payload.get("theme") or "当前主题"
        section = payload.get("section") or payload.get("chapter") or "所选教材内容"
        if case_enhanced:
            return f"围绕“{theme}”展开，结合本地案例脉络，把 {section} 的关键知识点放进真实任务情境。"
        return f"围绕“{theme}”展开，优先依据教材知识线组织任务场景，把 {section} 的关键知识点转成可讨论、可抉择的课堂叙事。"

    def _build_outline_response(self, outline: StoryOutlinePlan, retrieval_result: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "outline": [
                {
                    "id": scene.id,
                    "title": scene.title,
                    "sceneLabel": scene.scene_label,
                    "chapter": scene.chapter,
                    "challengeType": scene.challenge_type,
                    "sceneGoal": scene.scene_goal,
                    "knowledgeTargets": scene.knowledge_targets,
                    "dimensionTargets": scene.dimension_targets,
                }
                for scene in outline.scenes
            ],
            "knowledgeSummary": retrieval_result.get("textbook", {}).get("knowledgeSummary"),
            "caseSummary": retrieval_result.get("case", {}).get("spiritContext"),
            "outlineTrace": [
                {
                    "step": "outline_generated",
                    "chapter": scene.chapter,
                    "note": scene.evidence_focus or scene.scene_goal,
                    "sceneTitle": scene.title,
                }
                for scene in outline.scenes
            ],
            "skill": {"name": "openai-agents-outline", "category": "agents-sdk"},
        }

    def _build_skill_runs(
        self,
        intent: IntentAnalysis,
        retrieval_plan: RetrievalPlan,
        retrieval_trace: List[Dict[str, Any]],
        outline_payload: Dict[str, Any],
        story_payload: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        return [
            {
                "skill": {"name": "intent-parser", "category": "agents-sdk"},
                "trace": [
                    {
                        "step": "intent_analysis",
                        "note": intent.teacher_goal or intent.rationale,
                        "route": intent.task_type,
                    }
                ],
            },
            {
                "skill": {"name": "retrieval-planner", "category": "agents-sdk"},
                "trace": [
                    {
                        "step": "retrieval_plan",
                        "note": " -> ".join(retrieval_plan.domains),
                        "domain": ",".join(retrieval_plan.domains),
                    }
                ]
                + retrieval_trace,
            },
            {
                "skill": {"name": "outline-agent", "category": "agents-sdk"},
                "trace": outline_payload.get("outlineTrace", []),
            },
            {
                "skill": {"name": "scene-writer", "category": "agents-sdk"},
                "trace": [
                    {
                        "step": "story_generation",
                        "note": f"共生成 {len(story_payload.get('scenes', []))} 个剧情节点",
                    }
                ],
            },
        ]

    def _build_quality_report(
        self,
        story_payload: Dict[str, Any],
        payload: Dict[str, Any],
        retrieval_trace: List[Dict[str, Any]],
        source_template: Optional[str],
        intent: Optional[IntentAnalysis] = None,
        retrieval_plan: Optional[RetrievalPlan] = None,
    ) -> Dict[str, Any]:
        text_corpus = self._normalize_text(
            " ".join(
                [
                    story_payload.get("title", ""),
                    story_payload.get("synopsis", ""),
                    " ".join(scene.get("title", "") for scene in story_payload.get("scenes", [])),
                    " ".join(scene.get("narrative", "") for scene in story_payload.get("scenes", [])),
                    " ".join(scene.get("challenge", {}).get("prompt", "") for scene in story_payload.get("scenes", [])),
                    " ".join(scene.get("challenge", {}).get("explanation", "") for scene in story_payload.get("scenes", [])),
                ]
            )
        )
        scenes = story_payload.get("scenes", [])
        knowledge_points = payload.get("knowledgePoints") or story_payload.get("knowledgePoints", [])
        required_scene_hits = 2 if len(scenes) >= 4 else 1
        knowledge_summary = story_payload.get("knowledgeSummary") or ""
        if not knowledge_summary and retrieval_trace:
            knowledge_summary = retrieval_trace[0].get("note", "")
        knowledge_stats = self._build_knowledge_coverage_stats(
            scenes,
            knowledge_points,
            required_scene_hits,
            knowledge_summary=knowledge_summary,
            section=story_payload.get("section") or payload.get("section", ""),
            knowledge_path=story_payload.get("knowledgePath") or payload.get("knowledgePath", ""),
        )
        missing_knowledge = [item["knowledgePoint"] for item in knowledge_stats if item["sceneHits"] < item["requiredSceneHits"]]
        spirit_dimensions = payload.get("selectedDimensions") or story_payload.get("selectedDimensions", [])
        covered_dimensions = set()
        for scene in scenes:
            for option in scene.get("challenge", {}).get("options", []):
                for key in (option.get("spiritScore") or {}).keys():
                    covered_dimensions.add(key)
        missing_dimensions = [item for item in spirit_dimensions if item not in covered_dimensions]
        scientist = story_payload.get("scientist") or ""
        role_names = [item.get("name", "") for item in story_payload.get("roles", [])]
        viewpoint_issues = self._evaluate_viewpoint_quality(scenes, scientist, role_names)
        card_issues = self._evaluate_card_consistency(story_payload)
        science_issues = self._evaluate_science_scene_quality(scenes)
        spirit_issues = self._evaluate_spirit_scene_quality(scenes)
        rhythm_issues = self._evaluate_story_rhythm(scenes)
        evidence_issues = self._evaluate_evidence_density(scenes)
        quality_issues = viewpoint_issues + card_issues + science_issues + spirit_issues + rhythm_issues + evidence_issues
        return {
            "engine": "openai-agents-sdk",
            "pythonVersion": platform.python_version(),
            "sourceTemplate": source_template,
            "knowledgeCoverageMissing": missing_knowledge,
            "knowledgeCoverageMinScenes": required_scene_hits,
            "knowledgeCoverageStats": knowledge_stats,
            "dimensionCoverageMissing": missing_dimensions,
            "viewpointIssues": viewpoint_issues,
            "cardConsistencyIssues": card_issues,
            "scienceChallengeIssues": science_issues,
            "spiritChallengeIssues": spirit_issues,
            "rhythmIssues": rhythm_issues,
            "evidenceIssues": evidence_issues,
            "qualityRules": self._story_quality_rule_labels(),
            "retrievalTrace": retrieval_trace,
            "intent": intent.model_dump(by_alias=True) if intent else None,
            "retrievalPlan": retrieval_plan.model_dump(by_alias=True) if retrieval_plan else None,
            "needsTeacherConfirmation": bool(missing_knowledge or missing_dimensions or quality_issues),
        }

    def _build_knowledge_coverage_stats(
        self,
        scenes: List[Dict[str, Any]],
        knowledge_points: List[str],
        required_scene_hits: int,
        knowledge_summary: str = "",
        section: str = "",
        knowledge_path: str = "",
    ) -> List[Dict[str, Any]]:
        stats: List[Dict[str, Any]] = []
        for point in knowledge_points:
            normalized_point_keys = self._build_knowledge_match_keys(
                point,
                knowledge_summary=knowledge_summary,
                section=section,
                knowledge_path=knowledge_path,
            )
            scene_hits = 0
            for scene in scenes:
                scene_text = self._normalize_text(
                    " ".join(
                        [
                            scene.get("title", ""),
                            scene.get("narrative", ""),
                            scene.get("challenge", {}).get("prompt", ""),
                            scene.get("challenge", {}).get("explanation", ""),
                            " ".join(
                                f"{option.get('label', '')} {option.get('result', '')}"
                                for option in scene.get("challenge", {}).get("options", [])
                            ),
                        ]
                    )
                )
                if normalized_point_keys and any(match_key in scene_text for match_key in normalized_point_keys):
                    scene_hits += 1
            stats.append(
                {
                    "knowledgePoint": point,
                    "sceneHits": scene_hits,
                    "requiredSceneHits": required_scene_hits,
                }
            )
        return stats

    def _build_knowledge_match_keys(
        self,
        point: str,
        knowledge_summary: str = "",
        section: str = "",
        knowledge_path: str = "",
    ) -> List[str]:
        raw_point = str(point or "").strip()
        normalized_keys: List[str] = []
        for candidate in [
            raw_point,
            re.sub(r"^(?:第?[0-9一二三四五六七八九十百千]+[章节课单元]?\s*[-.、．]*)+", "", raw_point),
        ]:
            normalized = self._normalize_text(candidate)
            normalized = re.sub(r"^[0-9]+", "", normalized)
            if normalized and normalized not in normalized_keys:
                normalized_keys.append(normalized)
        for alias in self._derive_knowledge_aliases(
            raw_point,
            knowledge_summary=knowledge_summary,
            section=section,
            knowledge_path=knowledge_path,
        ):
            normalized = self._normalize_text(alias)
            if normalized and normalized not in normalized_keys:
                normalized_keys.append(normalized)
        return normalized_keys

    def _derive_knowledge_aliases(self, point: str, knowledge_summary: str = "", section: str = "", knowledge_path: str = "") -> List[str]:
        raw_point = str(point or "").strip()
        summary = str(knowledge_summary or "")
        section_text = str(section or "")
        corpus = f"{raw_point}\n{section_text}\n{summary}"
        normalized_point = self._normalize_text(raw_point)
        aliases: List[str] = []

        # When a "knowledge point" is actually a textbook section title, match the concrete concepts
        # introduced in that section rather than only the title string itself.
        section_title_like = any(token in normalized_point for token in ["怎样描述", "什么叫", "描述运动的快慢", "描述速度变化的快慢"])
        if section_title_like:
            for alias in self.kb_service.get_section_concept_aliases(knowledge_path):
                if alias not in aliases:
                    aliases.append(alias)
            concept_terms = list(COMMON_PHYSICS_KNOWLEDGE_TERMS) + [
                "平均速度",
                "瞬时速度",
                "速度变化",
                "加速度",
                "速度时间图像",
                "位移与时间之比",
            ]
            normalized_corpus = self._normalize_text(corpus)
            for term in concept_terms:
                normalized_term = self._normalize_text(term)
                if len(normalized_term) < 4:
                    continue
                if normalized_term in normalized_corpus and term not in aliases:
                    aliases.append(term)
            if "运动的快慢" in raw_point and "速度" not in aliases:
                aliases.append("速度")
        return aliases

    def _build_story_quality_rules(self) -> str:
        return json.dumps(
            {
                "主视角建模规则": [
                    "必须有明确主视角人物或团队，且前两幕持续可感知。",
                    "开场必须交代人物/团队为何承担任务，并说明任务压力与时代背景。",
                    "若学生端已完成团队选择，剧情应承接该选择并保持视角一致，不必重复入队提示文案。",
                    "视角层级可以是科学家本人、团队核心成员或青年成员，但必须选择合理且一致的一种。",
                ],
                "卡片一致性规则": [
                    "卡片名称、简介、标签要与剧情主视角保持一致。",
                    "卡片标签应能在剧情中的精神抉择或人物行动里得到体现。",
                ],
                "科学抉择生成规则": [
                    "科学抉择必须来自真实工程矛盾，而不是普通习题换壳。",
                    "每个科学节点都要同时包含知识点、工程约束、选择后果。",
                ],
                "精神抉择生成规则": [
                    "精神抉择必须由具体处境触发，选项之间要有真实代价和权衡。",
                    "不要直接提问“应具备什么精神”或“体现哪种精神”，而要让精神从行动中显现。",
                    "精神抉择的题干必须落成行动决策，而不是抽象价值判断。",
                    "精神抉择的选项必须是可执行做法，且至少两个选项具备现实合理性。",
                    "精神抉择的选项文案要像会议现场的发言，不要像标准答案或标签总结。",
                ],
                "节奏闭环规则": [
                    "开场建立任务，中段交替推进科学与精神抉择，后段出现结果反馈、高潮或复盘。",
                    "结尾必须能回流课堂总结，而不是戛然而止。",
                ],
                "案例复用规则": [
                    "高质量案例的主要用途是复用结构、节奏、提问方式、冲突设计和精神映射方法，不是直接搬运原剧情内容。",
                    "当教师输入的是通用物理主题或教材知识点时，禁止默认套用东方红一号、孙家栋团队等特定人物与事件细节。",
                    "只有教师明确指定人物、团队或案例主题时，才允许把对应案例内容作为主叙事语境；否则仅可借鉴其设计范式。",
                ],
                "历史细节与证据规则": [
                    "每幕至少要出现一种具体细节：时间、地点、人物关系、参数、设备或任务指标。",
                    "若证据不足，宁可写短，也不要空泛拔高或虚构关键史实。",
                ],
            },
            ensure_ascii=False,
            indent=2,
        )

    def _story_quality_rule_labels(self) -> List[str]:
        return [
            "主视角建模规则",
            "卡片一致性规则",
            "科学抉择生成规则",
            "精神抉择生成规则",
            "节奏闭环规则",
            "案例复用规则",
            "历史细节与证据规则",
            "自动质检规则",
        ]

    def _evaluate_viewpoint_quality(self, scenes: List[Dict[str, Any]], scientist: str, role_names: List[str]) -> List[str]:
        if not scenes:
            return ["缺少场景，无法建立主视角。"]
        first_two_text = self._normalize_text(" ".join((scene.get("narrative", "") + scene.get("challenge", {}).get("prompt", "")) for scene in scenes[:2]))
        issue_list: List[str] = []
        scientist_key = self._normalize_text(scientist)
        scientist_core = scientist_key.replace("团队", "").replace("小组", "").replace("总体组", "")
        if scientist_key and scientist_key not in first_two_text and (not scientist_core or scientist_core not in first_two_text):
            issue_list.append("前两幕未稳定点明主团队或主视角人物，代入感偏弱。")
        normalized_roles = [self._normalize_text(name) for name in role_names if name]
        if not any(keyword in first_two_text for keyword in ["任务", "负责", "承担", "指挥", "受命", "决定", "目标"]):
            issue_list.append("开场任务压力不够明确，主视角承担感偏弱。")
        return issue_list

    def _evaluate_card_consistency(self, story_payload: Dict[str, Any]) -> List[str]:
        card = story_payload.get("card") or {}
        if not card:
            return ["缺少学生端案例卡片信息。"]
        issues: List[str] = []
        text_corpus = self._normalize_text(
            " ".join(
                [
                    story_payload.get("title", ""),
                    story_payload.get("synopsis", ""),
                    " ".join(scene.get("narrative", "") for scene in story_payload.get("scenes", [])),
                ]
            )
        )
        card_name = self._normalize_text(card.get("name", ""))
        scientist = self._normalize_text(story_payload.get("scientist", ""))
        if card_name and scientist and card_name != scientist and scientist not in card_name and card_name not in scientist:
            issues.append("卡片名称与剧情主团队/主人物不一致。")
        card_intro = self._normalize_text(card.get("intro", ""))
        if card_intro:
            intro_terms = [term for term in [card_intro[:16], card_name.replace("团队", "")] if term]
            if not any(term in text_corpus for term in intro_terms):
                issues.append("卡片简介与剧情正文关联度偏弱。")
        card_tags = card.get("tags") or []
        selected_dimensions = story_payload.get("selectedDimensions") or []
        if card_tags and selected_dimensions and not set(card_tags).issubset(set(selected_dimensions)):
            issues.append("卡片标签超出了当前剧情声明的精神维度范围。")
        return issues

    def _evaluate_science_scene_quality(self, scenes: List[Dict[str, Any]]) -> List[str]:
        issues: List[str] = []
        engineering_terms = ["方案", "误差", "质量", "轨道", "入轨", "发射", "热控", "姿态", "测控", "结构", "参数", "窗口", "约束", "火箭", "卫星"]
        consequence_terms = ["失败", "成功", "影响", "后果", "风险", "延误", "入轨", "坠回", "失效", "推进"]
        for scene in scenes:
            challenge = scene.get("challenge", {})
            if challenge.get("type") != "science":
                continue
            option_text = " ".join(
                f"{option.get('label', '')} {option.get('result', '')}"
                for option in challenge.get("options", [])
            )
            scene_text = self._normalize_text(" ".join([scene.get("narrative", ""), challenge.get("prompt", ""), challenge.get("explanation", ""), option_text]))
            if not any(term in scene_text for term in engineering_terms):
                issues.append(f"{scene.get('id')} 缺少工程约束语境，更像普通习题。")
            if not any(term in scene_text for term in consequence_terms):
                issues.append(f"{scene.get('id')} 没有说清选择后果，科学抉择张力不足。")
        return issues

    def _evaluate_spirit_scene_quality(self, scenes: List[Dict[str, Any]]) -> List[str]:
        issues: List[str] = []
        generic_terms = ["最应该具备", "体现哪种精神", "哪种精神", "什么精神", "价值取向"]
        pressure_terms = ["任务", "风险", "压力", "分歧", "失败", "责任", "协同", "机会", "窗口", "复盘", "条件"]
        for scene in scenes:
            challenge = scene.get("challenge", {})
            if challenge.get("type") != "spirit":
                continue
            prompt_text = challenge.get("prompt", "")
            scene_text = self._normalize_text(" ".join([scene.get("narrative", ""), prompt_text, challenge.get("explanation", "")]))
            action_terms = ["怎么做", "如何处理", "如何推进", "如何决策", "如何回应", "会怎么做", "会如何", "做什么", "采取什么做法", "选择哪种做法", "提出什么方案", "发表意见"]
            if any(term in prompt_text for term in generic_terms):
                issues.append(f"{scene.get('id')} 精神题提问过于抽象，像直接问价值观。")
            if not any(term in prompt_text for term in action_terms):
                issues.append(f"{scene.get('id')} 精神题题干不像行动选择。")
            if not any(term in scene_text for term in pressure_terms):
                issues.append(f"{scene.get('id')} 缺少处境压力与代价权衡，精神抉择不够落地。")
            options = challenge.get("options", [])
            plausible_options = 0
            for option in options:
                label = option.get("label", "")
                if any(term in label for term in ["立即", "先", "组织", "协调", "汇报", "坚持", "暂停", "复核", "讨论", "采用", "保留", "开放", "安排", "推动", "建议", "支持", "申请", "承担", "提出"]):
                    plausible_options += 1
            if plausible_options < 2:
                issues.append(f"{scene.get('id')} 精神题选项不够像可执行行动。")
        return issues

    def _evaluate_story_rhythm(self, scenes: List[Dict[str, Any]]) -> List[str]:
        if not scenes:
            return ["缺少剧情节点，无法形成节奏闭环。"]
        issues: List[str] = []
        first_text = self._normalize_text(scenes[0].get("narrative", ""))
        ending_text = self._normalize_text(" ".join(scene.get("narrative", "") for scene in scenes[-2:]))
        if not any(keyword in first_text for keyword in ["任务", "目标", "决定", "负责", "受命", "加入"]):
            issues.append("开场没有快速建立任务与目标。")
        if not any(keyword in ending_text for keyword in ["成功", "宣布", "发射", "完成", "复盘", "总结", "图谱", "结局", "回望", "收束"]):
            issues.append("后段缺少明显结果反馈或复盘收束。")
        return issues

    def _evaluate_evidence_density(self, scenes: List[Dict[str, Any]]) -> List[str]:
        issues: List[str] = []
        detail_terms = ["年", "月", "北京", "上海", "酒泉", "会议室", "车间", "发射场", "火箭", "卫星", "轨道", "km/s", "kg", "rad/s", "总设计师", "团队"]
        for scene in scenes:
            scene_text = " ".join(
                [
                    scene.get("sceneLabel", ""),
                    scene.get("narrative", ""),
                    scene.get("challenge", {}).get("prompt", ""),
                    scene.get("challenge", {}).get("explanation", ""),
                ]
            )
            if not any(term in scene_text for term in detail_terms) and not any(char.isdigit() for char in scene_text):
                issues.append(f"{scene.get('id')} 缺少可感知的历史或工程细节。")
        return issues

    def _trace_from_result(self, domain: str, result: Dict[str, Any]) -> List[Dict[str, Any]]:
        paths = result.get("matchedPaths", [])[:3]
        if not paths:
            return [{"step": "retrieval_empty", "domain": domain, "note": "未命中更直接的本地材料"}]
        summary = result.get("knowledgeSummary") or result.get("spiritContext") or result.get("referenceSummary") or "已命中本地材料"
        trace = [
            {
                "step": "retrieval_hit",
                "domain": domain,
                "path": paths[0],
                "note": summary,
            }
        ]
        if len(paths) > 1:
            trace.append(
                {
                    "step": "retrieval_compact",
                    "domain": domain,
                    "note": f"另命中 {len(paths) - 1} 个相近来源，已压缩展示。",
                }
            )
        return trace

    def _dedupe_trace(self, trace: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        deduped: List[Dict[str, Any]] = []
        seen = set()
        for item in trace:
            key = (
                item.get("step", ""),
                item.get("domain", ""),
                item.get("path", ""),
                self._normalize_text(item.get("note", ""))[:160],
            )
            if key in seen:
                continue
            seen.add(key)
            deduped.append(item)
        return deduped

    def _locate_scene(
        self, story_payload: Dict[str, Any], scene_id: str
    ) -> Tuple[Dict[str, Any], Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
        scenes = story_payload.get("scenes", [])
        for index, scene in enumerate(scenes):
            if scene.get("id") == scene_id:
                prev_scene = scenes[index - 1] if index > 0 else None
                next_scene = scenes[index + 1] if index + 1 < len(scenes) else None
                return scene, prev_scene, next_scene
        raise KeyError(f"未找到场景：{scene_id}")

    def _normalize_text(self, value: str) -> str:
        return "".join(str(value or "").split()).replace("·", "").replace("-", "").replace("—", "")

    def _scene_content_signature(self, scene: Dict[str, Any]) -> str:
        challenge = scene.get("challenge") or {}
        options = challenge.get("options") or []
        option_parts = []
        for option in options:
            option_parts.append(
                "|".join(
                    [
                        str(option.get("id", "")),
                        self._normalize_text(option.get("label", "")),
                        self._normalize_text(option.get("result", "")),
                        "1" if option.get("correct") else "0",
                    ]
                )
            )
        return "||".join(
            [
                str(scene.get("id", "")),
                self._normalize_text(scene.get("title", "")),
                self._normalize_text(scene.get("narrative", "")),
                self._normalize_text(challenge.get("prompt", "")),
                self._normalize_text(challenge.get("explanation", "")),
                "::".join(option_parts),
            ]
        )

    def _slugify(self, value: str) -> str:
        normalized = self._normalize_text(value)
        ascii_only = "".join(ch.lower() if ch.isalnum() else "-" for ch in normalized)
        ascii_only = ascii_only.strip("-")
        return ascii_only or "story-card"

    def _build_retrieval_payload(self, payload: Dict[str, Any], retrieval_plan: RetrievalPlan) -> Dict[str, Any]:
        retrieval_payload = dict(payload)
        retrieval_payload["retrievalKeywords"] = list(
            dict.fromkeys(
                [
                    *(payload.get("knowledgePoints") or []),
                    *(retrieval_plan.primary_keywords or []),
                    retrieval_plan.chapter_focus,
                    retrieval_plan.section_focus,
                ]
            )
        )
        return retrieval_payload

    def _build_rewrite_scope_note(self, payload: Dict[str, Any]) -> str:
        rewrite_mode = payload.get("rewriteMode")
        if rewrite_mode == "difficulty":
            return (
                f"仅调整问题难度，目标为：{payload.get('difficultyLevel') or '保持当前'}。"
                "叙述风格、精神维度映射、场景推进顺序、scene id 与 challenge.type 必须保持稳定。"
            )
        if rewrite_mode == "narrative_style":
            return (
                f"仅调整叙述风格，目标为：{payload.get('styleTarget') or '保持当前'}。"
                "知识点、题目核心判断、精神维度映射和场景顺序不能被改写偏移。"
            )
        if rewrite_mode == "spirit_focus":
            return (
                f"仅调整精神维度强调方向，目标维度为：{payload.get('rewriteDimension') or '保持当前'}。"
                "知识问题难度、事实依据、剧情主线和题型结构要保持稳定。"
            )
        return "优先加强教师追问、课堂停顿和引导语，但不能改变当前场景承担的知识目标与节点类型。"
