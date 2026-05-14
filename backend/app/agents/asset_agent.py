from __future__ import annotations

import re
from typing import Dict, List, Optional

from ..services.image_provider import LinApiImageService
from ..services.llm_provider import DashScopeLLMService


class AssetPlannerAgent:
    VISUAL_BEATS = [
        {
            "phase": "开场建场",
            "shot": "远景建立镜头",
            "composition": "环境先行、人物次之",
            "purpose": "先交代时代、地点、任务背景，不急着给结果",
        },
        {
            "phase": "任务聚焦",
            "shot": "中景叙事镜头",
            "composition": "人物与关键器件同框",
            "purpose": "把问题压到具体对象、图纸、仪器或参数上",
        },
        {
            "phase": "分歧碰撞",
            "shot": "多人对角构图",
            "composition": "会议、争论、协同关系清楚",
            "purpose": "让观众感到方案冲突和推进阻力",
        },
        {
            "phase": "攻关求解",
            "shot": "近景动作镜头",
            "composition": "手部操作、设备细节、计算过程更突出",
            "purpose": "体现正在解决问题，而不是停留在讲述",
        },
        {
            "phase": "临界决断",
            "shot": "强透视动态镜头",
            "composition": "压迫感、倒计时感、视线集中在关键判断",
            "purpose": "把剧情推到最紧张的位置",
        },
        {
            "phase": "结果反馈",
            "shot": "开阔结果镜头",
            "composition": "让结果被看见，能一眼判断成败与后果",
            "purpose": "形成剧情推进后的显著变化",
        },
        {
            "phase": "余波复盘",
            "shot": "静态纪实镜头",
            "composition": "留白、沉静、强调人物关系与后续影响",
            "purpose": "用于失败复盘、总结、传承、收束",
        },
    ]
    VISUAL_VARIATION_AXES = [
        {
            "camera": "更强调环境与任务关系，人物不必占满画面",
            "grouping": "人物数量可以更少，突出单一决策者或小组核心",
            "action": "动作状态偏进入、观察、接手任务，而不是讨论定格",
            "subject": "任务背景、时代线索、工作现场整体关系更重要",
        },
        {
            "camera": "画面收束到问题对象附近，让注意力落在关键判断对象上",
            "grouping": "人物与任务对象并列出现，不强调群像排队",
            "action": "呈现指认、对照、判断、比较，而不是泛泛交流",
            "subject": "让参数、器件、图纸或现象成为画面中的明确焦点",
        },
        {
            "camera": "适合更有方向性的斜向关系和群体张力，不是正面站位",
            "grouping": "人物关系要形成主次，不要平均分布在画面里",
            "action": "突出分歧、协作、权衡或推进中的关系变化",
            "subject": "强调多个角色之间围绕同一任务目标的张力",
        },
        {
            "camera": "镜头更靠近执行过程，减少空泛背景信息",
            "grouping": "人物可以被局部截取，不需要人人完整出镜",
            "action": "突出操作、记录、演算、检验等进行中的动作",
            "subject": "执行细节和任务对象本身比人物合影更重要",
        },
        {
            "camera": "画面可以更集中、更有压迫感，视线收拢到关键瞬间",
            "grouping": "保留少量关键人物，不追求平均展示所有角色",
            "action": "突出决断、等待、确认、下注式的临界状态",
            "subject": "让成败所依附的关键对象或关键信息更醒目",
        },
        {
            "camera": "镜头可以拉开，让变化结果被整体看见",
            "grouping": "允许更完整的人群反馈，但要有明确观看方向",
            "action": "突出展示、验证、宣布、被看见，而不是继续争论",
            "subject": "结果变化、反馈对象、后果呈现是画面中心",
        },
        {
            "camera": "镜头更稳、更克制，允许更大的留白和距离感",
            "grouping": "人物关系保持克制，不做热闹群像",
            "action": "突出复盘、沉思、传承、整理后续，而非继续推进",
            "subject": "后续影响、残留痕迹、人物关系变化比动作更重要",
        },
    ]
    SHOT_HINT_RULES = [
        {
            "name": "launch_result",
            "keywords": ["发射", "返回舱", "入轨", "点火", "倒计时", "着陆", "升空", "落点", "轨道"],
            "weight": 14,
            "shot": "结果见证镜头",
            "composition": "关键设备、关键状态与现场反馈同时可见",
            "purpose": "让观众一眼看见任务结果或临界状态",
        },
        {
            "name": "control_room",
            "keywords": ["控制室", "控制台", "遥测", "指挥", "屏幕", "监控", "读数", "信号"],
            "weight": 13,
            "shot": "控制室观察镜头",
            "composition": "监控屏幕、控制台读数与少量关键人物同框",
            "purpose": "突出任务状态监控与临界判断，而不是泛泛开会",
        },
        {
            "name": "assembly_test",
            "keywords": ["总装", "厂房", "车间", "试验大厅", "装配", "吊装", "模型", "箭体", "卫星总装"],
            "weight": 13,
            "shot": "工程现场镜头",
            "composition": "设备尺度、工作现场和执行人员关系清楚，优先体现工业空间",
            "purpose": "让观众直接感知真实工程现场与设备尺度",
        },
        {
            "name": "calculation_verification",
            "keywords": ["计算", "测算", "校验", "验证", "参数", "公式", "模型", "数据", "轨道设计", "草图"],
            "weight": 12,
            "shot": "问题聚焦镜头",
            "composition": "人物与参数、图纸、仪器或数据界面同框",
            "purpose": "突出当前一幕正在处理的知识判断对象",
        },
        {
            "name": "operation_execution",
            "keywords": ["调试", "操作", "检修", "观察", "记录", "试验", "实验", "接线", "标定", "演算"],
            "weight": 12,
            "shot": "执行近景镜头",
            "composition": "动作过程、手部操作和任务对象比背景更重要",
            "purpose": "强调这一幕正在发生的动作和执行过程",
        },
        {
            "name": "transport_installation",
            "keywords": ["运输", "转运", "进场", "安装", "布设", "吊运", "塔架", "发射塔"],
            "weight": 11,
            "shot": "现场推进镜头",
            "composition": "设备移动路径、现场空间和关键工序同时可见",
            "purpose": "体现工程推进过程和现场节奏，而不是停留在室内讨论",
        },
        {
            "name": "discussion_conflict",
            "keywords": ["讨论", "争论", "权衡", "分歧", "方案", "会议", "协同"],
            "weight": 6,
            "shot": "关系推进镜头",
            "composition": "人物主次明确，围绕同一个任务对象形成关系张力",
            "purpose": "让画面服务当前一幕的方案碰撞或协作推进",
        },
    ]

    def __init__(self, image_service: LinApiImageService, llm_service: DashScopeLLMService):
        self.image_service = image_service
        self.llm_service = llm_service

    def plan(self, draft_id, story_payload: dict, gallery_result: dict, payload: Optional[dict] = None) -> dict:
        tasks = []
        payload = payload or {}
        strict_visual_intent = bool(payload.get("strictVisualIntent"))
        reference = gallery_result.get("referenceSummary") or ""
        reference_paths = gallery_result.get("matchedPaths", [])[:4]
        scenes = story_payload.get("scenes", [])
        story_context = self._build_story_context(story_payload, scenes)
        for index, scene in enumerate(scenes):
            prev_scene = scenes[index - 1] if index > 0 else None
            next_scene = scenes[index + 1] if index + 1 < len(scenes) else None
            beat = self._select_visual_beat(index, len(scenes), scene, prev_scene)
            variation = self._select_variation(index, beat)
            scene_profile = self._build_scene_profile(
                scene,
                prev_scene,
                next_scene,
                index,
                len(scenes),
                strict_visual_intent=strict_visual_intent,
            )
            local_prompt = self._build_local_prompt(scene, scene_profile, prev_scene, next_scene, beat, variation)
            global_prompt = self._build_global_prompt(story_payload, story_context, scene_profile, index, beat)
            prompt = self._compose_final_prompt(
                scene=scene,
                story_payload=story_payload,
                local_prompt=local_prompt,
                global_prompt=global_prompt,
                beat=beat,
                scene_profile=scene_profile,
            )
            tasks.append(
                {
                    "sceneId": scene.get("id"),
                    "assetType": "scene",
                    "prompt": prompt,
                    "reusedReference": reference or None,
                    "historySuggestion": (
                        f"优先参考图库中与“{scene.get('title', '')}”最接近的历史素材，"
                        f"但若参考内容与本幕事件、任务对象或人物动作不一致，一律以当前这一幕剧情为准。"
                    ),
                    "replacementSuggestion": "如果当前图更偏写实，可用上传替换；如果只是课堂氛围不够，可直接单节点重生成。",
                    "referencePaths": reference_paths,
                    "meta": {
                        "sceneTitle": scene.get("title"),
                        "storyPhase": beat["phase"],
                        "shotType": scene_profile["shot"],
                        "composition": scene_profile["composition"],
                        "variationHint": scene_profile["continuityHint"],
                        "sceneSummary": scene_profile["summary"],
                        "visualFocus": scene_profile["focus"],
                        "visualIntentMissing": scene_profile["visualIntentMissing"],
                        "strictVisualIntent": strict_visual_intent,
                        "globalPrompt": global_prompt,
                        "localPrompt": local_prompt,
                    },
                }
            )
        return {
            "draftId": draft_id,
            "storyId": story_payload.get("id"),
            "tasks": tasks,
            "gallerySummary": reference,
            "strictVisualIntent": strict_visual_intent,
        }

    def generate(self, prompt: str, size: str = "1024x1024", n: int = 1, extra=None) -> dict:
        normalized_prompt = self._normalize_prompt(prompt)
        result = self.image_service.generate(prompt=normalized_prompt, size=size, n=n, extra=extra)
        result["originalPrompt"] = prompt
        result["normalizedPrompt"] = normalized_prompt
        return result

    def _normalize_prompt(self, prompt: str) -> str:
        if not any("\u4e00" <= char <= "\u9fff" for char in prompt):
            return prompt
        if not self.llm_service.enabled:
            return prompt
        system_prompt = "You convert Chinese image requests into concise, production-ready English prompts for image generation. Output prompt only."
        user_prompt = (
            "请把下面的中文生图要求翻译并压缩成英文视觉提示词，保留主体、场景、风格、镜头感，"
            "不要解释，不要加编号，不要超过 60 个英文词。\n"
            f"{prompt}"
        )
        translated = self.llm_service.chat(system_prompt, user_prompt, temperature=0.2).strip()
        return translated or prompt

    def _build_story_context(self, story_payload: dict, scenes: List[dict]) -> Dict[str, str]:
        titles = [scene.get("title", "") for scene in scenes if scene.get("title")]
        challenge_types = [scene.get("challenge", {}).get("type", "") for scene in scenes]
        return {
            "theme": story_payload.get("theme", "教学叙事"),
            "titleLine": " -> ".join(titles[:8]),
            "knowledgeLine": "、".join((story_payload.get("knowledgePoints") or [])[:4]),
            "dimensionLine": "、".join((story_payload.get("selectedDimensions") or [])[:4]),
            "challengeLine": " -> ".join(item for item in challenge_types if item),
        }

    def _select_visual_beat(
        self,
        index: int,
        total: int,
        scene: dict,
        prev_scene: Optional[dict],
    ) -> Dict[str, str]:
        if total <= 1:
            beat = self.VISUAL_BEATS[1]
        else:
            mapped_index = round(index * (len(self.VISUAL_BEATS) - 1) / max(total - 1, 1))
            beat = self.VISUAL_BEATS[mapped_index]

        scene_label = f"{scene.get('chapter', '')}{scene.get('sceneLabel', '')}{scene.get('title', '')}"
        normalized_label = scene_label.replace(" ", "")

        if any(keyword in normalized_label for keyword in ["结果", "结局", "总结", "复盘", "收束", "尾声", "反馈"]):
            beat = self.VISUAL_BEATS[5 if "结果" in normalized_label else 6]

        if prev_scene and beat["phase"] == self._infer_prev_phase(prev_scene):
            fallback_index = (self.VISUAL_BEATS.index(beat) + 1) % len(self.VISUAL_BEATS)
            beat = self.VISUAL_BEATS[fallback_index]
        return beat

    def _infer_prev_phase(self, scene: dict) -> str:
        text = f"{scene.get('chapter', '')}{scene.get('sceneLabel', '')}{scene.get('title', '')}"
        if any(keyword in text for keyword in ["结果", "结局", "总结", "反馈"]):
            return "结果反馈"
        if any(keyword in text for keyword in ["复盘", "失败", "传承", "收束"]):
            return "余波复盘"
        return ""

    def _select_variation(self, index: int, beat: Dict[str, str]) -> Dict[str, str]:
        beat_index = self.VISUAL_BEATS.index(beat) if beat in self.VISUAL_BEATS else index % len(self.VISUAL_VARIATION_AXES)
        return self.VISUAL_VARIATION_AXES[min(beat_index, len(self.VISUAL_VARIATION_AXES) - 1)]

    def _build_local_prompt(
        self,
        scene: dict,
        scene_profile: Dict[str, str],
        prev_scene: Optional[dict],
        next_scene: Optional[dict],
        beat: Dict[str, str],
        variation: Dict[str, str],
    ) -> str:
        challenge = scene.get("challenge") or {}
        scene_type = "科学判断节点" if challenge.get("type") == "science" else "精神抉择节点"
        focus_line = scene_profile["focus"] or "突出当前节点的核心任务和抉择压力"
        next_hint = scene_profile["forwardHint"]
        prev_hint = scene_profile["backwardHint"]
        visual_intent = (scene.get("sceneVisualIntent") or "").strip()
        visual_intent_line = f"教师指定的本幕画面意图：{visual_intent}。" if visual_intent else ""
        strict_note = "当前已开启严格按画面意图生成，若教师已填写画面意图，必须优先服从，不要自行扩写到其他事件。" if scene_profile["strictVisualIntent"] else ""
        return (
            f"当前节点是{scene_type}，标题为“{scene.get('title', '')}”，场景为“{scene.get('sceneLabel', '')}”。"
            f"必须只表现这一幕正在发生的具体时刻，不要把其他幕的内容混进来。"
            f"{strict_note}"
            f"{visual_intent_line}"
            f"本幕重点：{focus_line}。"
            f"当前画面核心：{scene_profile['summary']}。"
            f"当前幕的首选现场类型是：{scene_profile['sceneAnchor']}。"
            f"优先采用{scene_profile['shot']}，构图要求{scene_profile['composition']}。"
            f"画面重心放在{scene_profile['focusObject']}，并通过{scene_profile['actionLine']}体现剧情推进。"
            f"可参考的镜头提醒：{variation['camera']}；{variation['grouping']}。"
            f"{scene_profile['diversityHint']}"
            f"{prev_hint}{next_hint}"
        )

    def _build_global_prompt(
        self,
        story_payload: dict,
        story_context: Dict[str, str],
        scene_profile: Dict[str, str],
        index: int,
        beat: Dict[str, str],
    ) -> str:
        total = max(len(story_payload.get("scenes", [])), 1)
        progress = f"第 {index + 1} / {total} 幕"
        knowledge_line = story_context.get("knowledgeLine") or "当前教材知识线"
        dimension_line = story_context.get("dimensionLine") or "当前精神维度"
        return (
            f"整剧主题是“{story_context.get('theme', '教学叙事')}”，但本次只为{progress}生成单幕画面。"
            f"这一幕承接整剧知识线“{knowledge_line}”和精神线“{dimension_line}”，"
            f"同时必须严格服从当前幕的事件摘要“{scene_profile['summary']}”。"
            f"整体保持历史纪实、真实工程细节和可教学展示感，"
            f"但不要生成整剧海报式总览，不要被固定场景模板覆盖掉本幕实际内容。"
            f"如果这一幕存在设备、控制台、图纸、公式、发射场、厂房或操作过程，就优先把这些对象直接画出来。"
        )

    def _compose_final_prompt(
        self,
        scene: dict,
        story_payload: dict,
        local_prompt: str,
        global_prompt: str,
        beat: Dict[str, str],
        scene_profile: Dict[str, str],
    ) -> str:
        existing = (scene.get("imagePrompt") or "").strip()
        prompt_parts = [
            f"{story_payload.get('theme', '教学叙事')}互动叙事单帧插图",
            global_prompt,
            local_prompt,
            f"统一风格：历史纪实、真实工程细节、电影感光线、清晰可辨的时代环境；本幕重点是{scene_profile['purpose'] or beat['purpose']}。",
            (
                "避免站成一排的合影式画面，避免每一幕都像总结海报，"
                "避免只画人物站立不体现任务对象，避免连续多幕都退化成同类白板讨论图。"
            ),
            (
                "除非本幕文本明确强调会议表决、方案争论或多人协同碰撞，"
                "否则不要默认生成围桌开会、整排听汇报、白板授课式画面。"
            ),
            "如果当前幕写的是判断、操作、验证、分歧或结果反馈，就必须把对应的对象、动作或结果直接画出来，不要只画抽象氛围。",
        ]
        if existing:
            prompt_parts.insert(1, f"已有画面意图仅作参考，不要机械照搬，更不能偏离本幕剧情：{existing}。")
        return "".join(part for part in prompt_parts if part)

    def _build_scene_profile(
        self,
        scene: dict,
        prev_scene: Optional[dict],
        next_scene: Optional[dict],
        index: int,
        total: int,
        strict_visual_intent: bool = False,
    ) -> Dict[str, str]:
        challenge = scene.get("challenge") or {}
        raw_parts = [
            scene.get("sceneVisualIntent", ""),
            scene.get("title", ""),
            scene.get("sceneLabel", ""),
            scene.get("narrative", ""),
            challenge.get("prompt", ""),
            challenge.get("explanation", ""),
        ]
        sentences = self._extract_sentences(raw_parts)
        summary = "；".join(sentences[:3]) if sentences else f"第 {index + 1} 幕的关键教学场景"
        visual_intent = (scene.get("sceneVisualIntent") or "").strip()
        if visual_intent:
            focus = visual_intent
        else:
            focus = "；".join(sentences[1:3]) if len(sentences) > 1 else summary
        joined = " ".join(part for part in raw_parts if part)
        shot_hint = self._infer_shot_hint(joined)
        focus_object = self._infer_focus_object(scene, challenge, sentences)
        action_line = self._infer_action_line(scene, challenge, sentences)
        scene_anchor = self._infer_scene_anchor(joined, shot_hint)
        backward_hint = ""
        if prev_scene and prev_scene.get("title"):
            backward_hint = f"不要重复上一幕“{prev_scene.get('title')}”的同类画面组织。"
        forward_hint = ""
        if next_scene and next_scene.get("title"):
            forward_hint = f"画面应保留将进入“{next_scene.get('title')}”的推进感，而不是提前总结。"
        diversity_hint = self._build_diversity_hint(index, shot_hint, prev_scene)
        return {
            "summary": summary,
            "focus": focus,
            "shot": shot_hint["shot"],
            "composition": shot_hint["composition"],
            "purpose": shot_hint["purpose"],
            "focusObject": focus_object,
            "actionLine": action_line,
            "sceneAnchor": scene_anchor,
            "diversityHint": diversity_hint,
            "backwardHint": backward_hint,
            "forwardHint": forward_hint,
            "continuityHint": f"第 {index + 1} / {total} 幕，按当前幕事件推进，不扩写整剧。",
            "visualIntentMissing": not bool(visual_intent),
            "strictVisualIntent": strict_visual_intent,
        }

    def _extract_sentences(self, parts: List[str]) -> List[str]:
        cleaned: List[str] = []
        for part in parts:
            text = re.sub(r"\s+", " ", (part or "").strip())
            if not text:
                continue
            for fragment in re.split(r"[。！？!?；;\n]+", text):
                fragment = fragment.strip("，,：: ")
                if len(fragment) >= 4 and fragment not in cleaned:
                    cleaned.append(fragment)
        return cleaned

    def _infer_shot_hint(self, text: str) -> Dict[str, str]:
        normalized = text.replace(" ", "")
        best_rule = None
        best_score = 0
        for rule in self.SHOT_HINT_RULES:
            score = sum(1 for keyword in rule["keywords"] if keyword in normalized)
            weighted_score = score * rule.get("weight", 1)
            if rule.get("name") == "discussion_conflict" and self._has_stronger_engineering_signal(normalized):
                weighted_score -= 12
            if weighted_score > best_score:
                best_rule = rule
                best_score = weighted_score
        if best_rule:
            return best_rule
        return {
            "shot": "叙事纪实镜头",
            "composition": "人物、场景和任务对象关系清楚，优先服务当前一幕的事件表达",
            "purpose": "让观众准确看懂这一幕正在发生什么，而不是只感受抽象气氛",
        }

    def _has_stronger_engineering_signal(self, text: str) -> bool:
        engineering_keywords = [
            "控制室",
            "控制台",
            "遥测",
            "总装",
            "厂房",
            "车间",
            "试验",
            "调试",
            "计算",
            "公式",
            "参数",
            "轨道",
            "发射",
            "点火",
            "塔架",
            "吊装",
            "运输",
            "安装",
        ]
        return any(keyword in text for keyword in engineering_keywords)

    def _infer_scene_anchor(self, text: str, shot_hint: Dict[str, str]) -> str:
        normalized = text.replace(" ", "")
        if any(keyword in normalized for keyword in ["控制室", "控制台", "遥测", "屏幕", "监控"]):
            return "控制室/监控席位/读数界面"
        if any(keyword in normalized for keyword in ["总装", "厂房", "车间", "吊装", "模型", "箭体", "卫星总装"]):
            return "总装厂房/试验大厅/设备现场"
        if any(keyword in normalized for keyword in ["发射", "点火", "塔架", "倒计时", "升空", "入轨"]):
            return "发射场/塔架/临界任务现场"
        if any(keyword in normalized for keyword in ["计算", "公式", "参数", "校验", "轨道设计", "草图"]):
            return "计算桌面/图纸/公式推导现场"
        if any(keyword in normalized for keyword in ["运输", "安装", "转运", "进场"]):
            return "运输安装现场/工序推进空间"
        if shot_hint.get("shot") == "关系推进镜头":
            return "围绕单一任务对象的协作或分歧现场"
        return "当前幕最具体的任务现场与关键对象"

    def _build_diversity_hint(self, index: int, shot_hint: Dict[str, str], prev_scene: Optional[dict]) -> str:
        if index == 0:
            return "第一幕要先建立任务世界，不要直接退化成普通课堂讨论图。"
        prev_text = ""
        if prev_scene:
            prev_text = " ".join(
                str(part or "")
                for part in [
                    prev_scene.get("sceneVisualIntent", ""),
                    prev_scene.get("title", ""),
                    prev_scene.get("sceneLabel", ""),
                    (prev_scene.get("challenge") or {}).get("prompt", ""),
                ]
            )
        prev_hint = self._infer_shot_hint(prev_text) if prev_text.strip() else None
        if prev_hint and prev_hint.get("shot") == shot_hint.get("shot"):
            return "与上一幕更换现场类型、人物组织或观察距离，避免连续两幕像同一张会议纪实图。"
        if shot_hint.get("shot") == "关系推进镜头":
            return "即使需要表现分歧，也要让图纸、设备、参数或任务对象成为画面中心，不能只剩多人围坐。"
        return "这一幕要用不同于相邻幕的任务对象或空间关系来建立区分度。"

    def _infer_focus_object(self, scene: dict, challenge: dict, sentences: List[str]) -> str:
        visual_intent = (scene.get("sceneVisualIntent") or "").strip()
        if visual_intent:
            return visual_intent
        for value in [
            scene.get("sceneLabel"),
            challenge.get("type"),
            scene.get("title"),
        ]:
            if value:
                return f"当前幕最关键的任务对象与场景线索（{value}）"
        return sentences[0] if sentences else "当前幕的任务对象"

    def _infer_action_line(self, scene: dict, challenge: dict, sentences: List[str]) -> str:
        visual_intent = (scene.get("sceneVisualIntent") or "").strip()
        if visual_intent:
            return f"教师指定的画面呈现目标：{visual_intent}"
        prompt = (challenge.get("prompt") or "").strip()
        narrative = (scene.get("narrative") or "").strip()
        if prompt:
            return f"教师追问与角色判断动作：{prompt}"
        if narrative:
            return f"当前幕叙事动作：{narrative}"
        return sentences[0] if sentences else "当前幕的关键动作"
