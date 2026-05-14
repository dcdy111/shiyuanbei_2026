from __future__ import annotations

from pathlib import Path
import re

from ..services.llm_provider import DashScopeLLMService
from ..services.web_search import TavilyWebSearchService


class QATutorAgent:
    def __init__(self, llm_service: DashScopeLLMService, web_search_service: TavilyWebSearchService):
        self.llm_service = llm_service
        self.web_search_service = web_search_service

    def answer(self, payload: dict, local_result: dict) -> dict:
        structured, online_sources, online_evidence, qa_strategy, online_meta = self._prepare_answer_materials(payload, local_result)

        if self.llm_service.enabled and (local_result.get("evidenceSnippets") or online_evidence):
            fallback = {
                "directAnswer": structured["directAnswer"],
                "summary": structured["summary"],
                "keyPoints": structured["keyPoints"],
                "evidenceHighlights": structured["evidenceHighlights"],
            }
            system_prompt = "你是教师备课问答助手。请严格依据给定本地证据和联网补充回答，不要杜撰，只输出 JSON。"
            snippets = "\n".join(f"- {item['snippet']}" for item in local_result.get("evidenceSnippets", [])[:6])
            prompt_template = self._load_prompt_template()
            user_prompt = (
                f"{prompt_template}\n\n"
                f"问题：{payload.get('question', '')}\n"
                f"本地证据：\n{snippets}\n\n"
                f"联网补充：\n" + "\n".join(f"- {item}" for item in online_evidence[:4]) + "\n\n"
                "请输出 JSON，字段为 directAnswer、summary、keyPoints、evidenceHighlights。"
            )
            generated = self.llm_service.chat_json(system_prompt, user_prompt, fallback)
            structured["directAnswer"] = generated.get("directAnswer") or structured["directAnswer"]
            structured["summary"] = generated.get("summary") or structured["summary"]
            structured["keyPoints"] = self._normalize_points(generated.get("keyPoints"), structured["keyPoints"])
            structured["evidenceHighlights"] = self._normalize_points(
                generated.get("evidenceHighlights"), structured["evidenceHighlights"]
            )
            if online_evidence and qa_strategy == "online_first":
                structured["answerMode"] = "llm_web_summary"
            else:
                structured["answerMode"] = "llm_summary"

        answer = self._compose_answer_text(structured)
        return self._build_answer_payload(
            payload,
            local_result,
            structured,
            answer,
            online_sources,
            online_evidence,
            qa_strategy,
            online_meta,
        )

    def answer_stream(self, payload: dict, local_result: dict, emit) -> dict:
        structured, online_sources, online_evidence, qa_strategy, online_meta = self._prepare_answer_materials(payload, local_result)
        answer_text = ""

        if self.llm_service.enabled and (local_result.get("evidenceSnippets") or online_evidence):
            emit({"type": "status", "message": "正在组织回答"})
            system_prompt = "你是教师备课问答助手。请严格依据给定本地证据和联网补充直接回答问题，不要杜撰，不要输出 JSON。"
            snippets = "\n".join(f"- {item['snippet']}" for item in local_result.get("evidenceSnippets", [])[:6])
            prompt_template = self._load_prompt_template()
            user_prompt = (
                f"{prompt_template}\n\n"
                f"问题：{payload.get('question', '')}\n"
                f"本地证据：\n{snippets}\n\n"
                f"联网补充：\n" + "\n".join(f"- {item}" for item in online_evidence[:4]) + "\n\n"
                "请先直接回答，再给出简短摘要和 2-4 个要点。"
            )
            for delta in self.llm_service.chat_stream(system_prompt, user_prompt, temperature=0.2) or []:
                answer_text += delta
                emit({"type": "delta", "delta": delta})

        if not answer_text:
            answer_text = self._compose_answer_text(structured)
            emit({"type": "status", "message": "正在返回本地整理结果"})
            for chunk in self._chunk_text(answer_text):
                emit({"type": "delta", "delta": chunk})

        final_answer = answer_text.strip() or self._compose_answer_text(structured)
        return self._build_answer_payload(
            payload,
            local_result,
            structured,
            final_answer,
            online_sources,
            online_evidence,
            qa_strategy,
            online_meta,
        )

    def _prepare_answer_materials(self, payload: dict, local_result: dict):
        structured = self._build_structured_fallback(payload, local_result)
        online_sources = []
        online_evidence = []
        qa_strategy = payload.get("qaStrategy") or self._infer_strategy(payload.get("question", ""))
        online_meta = {}

        allow_online = payload.get("allowOnlineSearch", True)
        needs_online = allow_online and (
            bool(local_result.get("needsOnlineFallback"))
            or qa_strategy == "online_first"
            or qa_strategy == "hybrid"
        )
        if needs_online:
            online_search = self.web_search_service.search(payload.get("question", ""))
            online_meta = {
                "filter": online_search.get("filter", {}),
                "providerEnabled": online_search.get("enabled", False),
            }
            online_sources = [
                {
                    "title": item.get("title", "联网补充来源"),
                    "path": item.get("url", ""),
                    "credibility": item.get("credibility", ""),
                    "domain": item.get("domain", ""),
                }
                for item in online_search.get("results", [])[:3]
            ]
            online_evidence = [item.get("snippet", "") for item in online_search.get("results", [])[:4] if item.get("snippet")]
            if online_evidence:
                structured["summary"] = self._merge_summary(structured["summary"], online_evidence[0])
                if qa_strategy == "online_first" and not local_result.get("evidenceSnippets"):
                    structured["answerMode"] = "web_fallback"
                elif qa_strategy == "online_first":
                    structured["answerMode"] = "web_first_blended"
                else:
                    structured["answerMode"] = "local_plus_web" if local_result.get("evidenceSnippets") else "web_fallback"
                structured["keyPoints"] = self._normalize_points(structured["keyPoints"] + online_evidence[:2], structured["keyPoints"])
        return structured, online_sources, online_evidence, qa_strategy, online_meta

    def _build_answer_payload(
        self,
        payload: dict,
        local_result: dict,
        structured: dict,
        answer: str,
        online_sources: list[dict],
        online_evidence: list[str],
        qa_strategy: str,
        online_meta: dict,
    ) -> dict:
        direct_answer = structured["directAnswer"]
        if answer:
            direct_answer = self._clean_sentence(answer.split("\n\n", 1)[0]) or direct_answer
        preferred_fallback = (online_meta.get("filter") or {}).get("mode") == "preferred_missing_fallback"
        return {
            "question": payload.get("question", ""),
            "answer": answer,
            "directAnswer": direct_answer,
            "summary": structured["summary"],
            "keyPoints": structured["keyPoints"],
            "followUpQuestions": structured["followUpQuestions"],
            "evidenceHighlights": structured["evidenceHighlights"],
            "sourceItems": structured["sourceItems"],
            "answerMode": structured["answerMode"],
            "retrievalTrace": local_result.get("retrievalTrace", []),
            "skill": local_result.get("skill", {}),
            "sources": local_result.get("matchedPaths", []),
            "localEvidence": [item["snippet"] for item in local_result.get("evidenceSnippets", [])[:5]],
            "onlineEvidence": online_evidence,
            "onlineSources": online_sources,
            "needsTeacherConfirmation": bool(
                (local_result.get("needsOnlineFallback") and not online_evidence)
                or (qa_strategy == "online_first" and not online_sources)
                or preferred_fallback
            ),
            "qaStrategy": qa_strategy,
        }

    def _chunk_text(self, text: str, chunk_size: int = 24):
        value = text or ""
        for index in range(0, len(value), chunk_size):
            yield value[index : index + chunk_size]

    def _build_structured_fallback(self, payload: dict, local_result: dict) -> dict:
        question = payload.get("question", "")
        candidates = local_result.get("rankedCandidates", [])
        evidence_snippets = [item["snippet"] for item in local_result.get("evidenceSnippets", [])[:6]]
        source_items = [self._build_source_item(item["path"]) for item in candidates[:3]]
        direct_answer = self._direct_answer_from_question(question, evidence_snippets)
        summary = self._build_summary(direct_answer, candidates)
        key_points = self._build_key_points(question, evidence_snippets)
        follow_up_questions = self._build_follow_up_questions(
            question,
            direct_answer,
            key_points,
            candidates,
            evidence_snippets,
        )
        evidence_highlights = evidence_snippets[:3] if evidence_snippets else ["当前本地知识库未命中更直接的证据。"]
        return {
            "directAnswer": direct_answer,
            "summary": summary,
            "keyPoints": key_points,
            "followUpQuestions": follow_up_questions,
            "evidenceHighlights": evidence_highlights,
            "sourceItems": source_items,
            "answerMode": "local_summary",
        }

    def _direct_answer_from_question(self, question: str, evidence_snippets: list[str]) -> str:
        if evidence_snippets:
            return self._clean_sentence(evidence_snippets[0])
        return "当前本地知识库没有命中足够直接的证据，建议补充更明确的人物、事件或教材范围。"

    def _build_summary(self, direct_answer: str, candidates: list[dict]) -> str:
        if not candidates:
            return "本地知识库暂未找到足够支撑回答的片段，建议补充更明确的人物、概念或教材范围。"
        titles = [self._build_source_item(item["path"])["title"] for item in candidates[:2]]
        return f"{direct_answer} 当前回答主要依据本地知识库中的 { '、'.join(titles) } 等材料整理。"

    def _build_key_points(self, question: str, evidence_snippets: list[str]) -> list[str]:
        points = []
        normalized_question = re.sub(r"[？?。！!，,\s]", "", question)
        for snippet in evidence_snippets:
            cleaned = self._clean_sentence(snippet)
            normalized_cleaned = re.sub(r"[？?。！!，,\s]", "", cleaned)
            if (
                cleaned
                and cleaned not in points
                and not cleaned.startswith("关键要点")
                and normalized_question not in normalized_cleaned
            ):
                points.append(cleaned)
            if len(points) >= 4:
                break
        if not points:
            points.extend(
                [
                    "当前回答优先依据本地命中的教材、案例或知识库片段整理。",
                    "如果问题涉及具体人物、时间或版本，请补充更明确范围后再检索。",
                ]
            )
        return points[:4]

    def _compose_answer_text(self, structured: dict) -> str:
        sections = [structured["directAnswer"]]
        if structured["summary"]:
            sections.append(f"摘要：{structured['summary']}")
        if structured["keyPoints"]:
            sections.append("要点：\n" + "\n".join(f"- {item}" for item in structured["keyPoints"][:4]))
        return "\n\n".join(item for item in sections if item)

    def _merge_summary(self, original: str, online_snippet: str) -> str:
        if not original:
            return f"联网补充显示：{online_snippet}"
        return f"{original} 联网补充：{self._clean_sentence(online_snippet)}"

    def _infer_strategy(self, question: str) -> str:
        question = question or ""
        if any(keyword in question.lower() for keyword in ["最新", "最近", "官网", "api", "sdk", "tavily", "openai", "模型", "版本"]):
            return "online_first"
        if any(keyword in question for keyword in ["是什么", "怎么用", "区别", "服务", "平台"]):
            return "hybrid"
        return "local_first"

    def _build_source_item(self, path_text: str) -> dict:
        path = Path(path_text)
        title = path.stem.replace("-", " ")
        try:
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip().startswith("#"):
                    title = line.strip().lstrip("#").strip()
                    break
        except OSError:
            pass
        return {"title": title or path.name, "path": path_text}

    def _load_prompt_template(self) -> str:
        prompt_path = Path(__file__).resolve().parents[3] / "knowledge" / "prompts" / "qa_answering.md"
        if prompt_path.exists():
            return prompt_path.read_text(encoding="utf-8")
        return "请先给出直接回答，再给出摘要、要点和证据。"

    def _normalize_points(self, value, fallback: list[str]) -> list[str]:
        normalized = self._collect_markdown_points(value)
        if normalized:
            return normalized[:4]
        return self._collect_markdown_points(fallback)[:4] or fallback

    def _collect_markdown_points(self, value) -> list[str]:
        if isinstance(value, str):
            values = [value]
        elif isinstance(value, list):
            values = [str(item) for item in value if str(item).strip()]
        else:
            return []

        points: list[str] = []
        seen: set[str] = set()

        for raw in values:
            text = str(raw or "").strip()
            if not text:
                continue

            text = text.replace("\r\n", "\n")
            text = re.sub(r"^\s*#{1,6}\s*", "", text, flags=re.MULTILINE)
            text = re.sub(r"^\s*(?:摘要|要点|关键要点|证据|补充说明)\s*[:：]\s*", "", text, flags=re.MULTILINE)

            segments = re.split(r"\n(?=\s*(?:[-*+]\s+|\d+[.)、]\s+))", text)
            for segment in segments:
                candidate = segment.strip()
                if not candidate:
                    continue
                candidate = re.sub(r"^\s*[-*+]\s+", "", candidate)
                candidate = re.sub(r"^\s*\d+[.)、]\s+", "", candidate)
                candidate = re.sub(r"\n{2,}", "\n", candidate).strip()
                key = re.sub(r"\s+", " ", candidate)
                if not key or key in seen:
                    continue
                seen.add(key)
                points.append(candidate)
        return points

    def _build_follow_up_questions(
        self,
        question: str,
        direct_answer: str,
        key_points: list[str],
        candidates: list[dict],
        evidence_snippets: list[str],
    ) -> list[str]:
        question = (question or "").strip()
        key_points = [str(item).strip(" -") for item in key_points if str(item).strip()]
        evidence_snippets = [self._clean_sentence(item) for item in evidence_snippets if self._clean_sentence(item)]
        suggestions: list[str] = []
        source_titles = [
            self._build_source_item(item["path"])["title"]
            for item in candidates[:3]
            if item.get("path")
        ]
        primary_text = " ".join([question, direct_answer])
        context_text = " ".join([question, direct_answer, *key_points, *source_titles, *evidence_snippets])

        def add(text: str):
            text = re.sub(r"\s+", " ", (text or "").strip())
            if not text or text in suggestions:
                return
            suggestions.append(text)

        if "第一宇宙速度" in primary_text:
            if "万有引力" in context_text or "向心力" in context_text:
                add("这里为什么可以把万有引力直接看成维持卫星轨道的向心力？")
            if "质量无关" in context_text:
                add("第一宇宙速度为什么和卫星质量无关，而主要取决于地球参数？")
            add("如果不再假设是贴近地表的圆轨道，这个速度条件要怎么理解？")
            if any(marker in context_text for marker in ["东方红一号", "入轨", "长征一号"]):
                add("把这个概念放回真实发射任务里，最关键的入轨条件到底是什么？")

        if any(marker in primary_text for marker in ["东方红一号", "长征一号", "入轨", "预定轨道"]):
            if any(marker in context_text for marker in ["第一宇宙速度", "万有引力", "圆周运动"]):
                add("东方红一号为什么能拿来把“入轨”这件事讲得更具体？")
            add("这个工程里最值得学生继续讨论的判断，究竟是技术问题还是组织问题？")
            if "关系" in question or "关联" in question:
                add("把这几个对象串成一条线后，先后因果关系应该怎么讲才不乱？")

        if any(name in primary_text for name in ["钱学森", "孙家栋", "赵九章", "王希季"]):
            target = next((name for name in ["钱学森", "孙家栋", "赵九章", "王希季"] if name in question), "")
            if not target:
                target = next((name for name in ["钱学森", "孙家栋", "赵九章", "王希季"] if name in direct_answer), "")
            if target:
                add(f"{target}在这件事里真正拍板或推动的关键环节是什么？")
                add(f"如果不把{target}只当人物介绍，围绕他最值得继续追问的工程问题是什么？")

        if "关系" in question or "关联" in question:
            add("如果继续往下追，最值得先厘清的是分工关系、时间顺序，还是技术依赖？")

        if any(marker in context_text for marker in ["课堂", "教材", "教学", "案例"]):
            add("如果把这个回答带回课堂，学生最可能卡住的那一步会是哪一步？")

        for point in key_points[:4]:
            point_text = point.split("：", 1)[-1].strip() if "：" in point else point
            if not point_text or len(point_text) < 6:
                continue
            if "圆周运动" in point_text:
                add("如果把圆周运动这个前提拿掉，这里的结论最先会变在哪里？")
            elif "工程" in point_text or "协同" in point_text:
                add("这里最能体现工程协同难度的环节，具体落在哪一步？")
            elif "关键时间" in point:
                add("这个时间点为什么关键，它前后分别解决了什么问题？")

        for title in source_titles:
            cleaned_title = self._clean_sentence(title)
            if not cleaned_title:
                continue
            if "概览" in cleaned_title or "overview" in cleaned_title.lower():
                continue
            add(f"如果回到“{cleaned_title}”这份材料，最值得继续深挖的细节是什么？")
            break

        if len(suggestions) < 2:
            for snippet in evidence_snippets[:3]:
                if "因为" in snippet:
                    topic = snippet.split("因为", 1)[-1].strip("，。； ")
                    if topic:
                        add(f"这里提到“{topic}”，它为什么会直接影响这个结论？")
                if "关键" in snippet:
                    add("这段材料里被强调为“关键”的地方，为什么比别的信息更重要？")

        if len(suggestions) < 2:
            return []

        return suggestions[:3]

    def _clean_sentence(self, text: str) -> str:
        compact = re.sub(r"#+\s*", "", text or "")
        compact = re.sub(r"\s+", " ", compact).strip(" -；，。")
        compact = compact.replace("## 关键要点", "").replace("# ", "")
        return compact[:120]
