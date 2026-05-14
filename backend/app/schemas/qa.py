from __future__ import annotations

from typing import List

from pydantic import BaseModel, Field


class QASourceItem(BaseModel):
    title: str
    path: str
    credibility: str = ""
    domain: str = ""


class QAResponse(BaseModel):
    question: str
    answer: str
    direct_answer: str = Field(default="", alias="directAnswer")
    summary: str = ""
    key_points: List[str] = Field(default_factory=list, alias="keyPoints")
    follow_up_questions: List[str] = Field(default_factory=list, alias="followUpQuestions")
    evidence_highlights: List[str] = Field(default_factory=list, alias="evidenceHighlights")
    source_items: List[QASourceItem] = Field(default_factory=list, alias="sourceItems")
    answer_mode: str = Field(default="local_summary", alias="answerMode")
    retrieval_trace: List[dict] = Field(default_factory=list, alias="retrievalTrace")
    skill: dict = Field(default_factory=dict)
    sources: List[str] = Field(default_factory=list)
    local_evidence: List[str] = Field(default_factory=list, alias="localEvidence")
    online_evidence: List[str] = Field(default_factory=list, alias="onlineEvidence")
    needs_teacher_confirmation: bool = Field(default=False, alias="needsTeacherConfirmation")
    online_sources: List[QASourceItem] = Field(default_factory=list, alias="onlineSources")
    qa_strategy: str = Field(default="local_first", alias="qaStrategy")
