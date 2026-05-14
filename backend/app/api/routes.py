import platform
import base64
import uuid
import hashlib
from datetime import datetime
from pathlib import Path
import json
import queue
import threading

from flask import Blueprint, current_app, jsonify, request, send_from_directory, abort, Response, stream_with_context
import requests
from sqlalchemy.exc import IntegrityError
from werkzeug.utils import secure_filename

from ..agents.asset_agent import AssetPlannerAgent
from ..agents.director import StoryDirectorAgent
from ..agents.publish_agent import PublishFormatterAgent
from ..agents.qa_agent import QATutorAgent
from ..extensions import db
from ..models import (
    Classroom,
    ConversationSession,
    Student,
    StudentAttempt,
    StudentAttemptAnswer,
    StoryDraft,
    StoryAsset,
    StoryPublished,
    StoryPublishBinding,
    Teacher,
)
from ..services.archive_catalog import ArchiveCatalogService
from ..services.image_provider import LinApiImageService
from ..services.analytics import (
    build_analytics_classroom_options,
    build_analytics_overview,
    build_classroom_analytics,
    build_classroom_story_options,
    build_draft_story_analytics,
    build_story_analytics,
    build_student_analytics,
)
from ..services.knowledge_base import KnowledgeBaseService
from ..services.llm_provider import DashScopeLLMService
from ..services.story_generator import duplicate_draft_payload
from ..services.teacher_memory import TeacherMemoryService
from ..services.title_catalog import ensure_story_title_catalog, generate_story_title_catalog, resolve_title_result_with_override
from ..services.web_search import TavilyWebSearchService


api_bp = Blueprint("api", __name__)


def _primary_teacher_account() -> str:
    return (current_app.config.get("PRIMARY_TEACHER_ACCOUNT") or "").strip()


def _ensure_primary_teacher_account(account: str):
    primary_account = _primary_teacher_account()
    if primary_account and account != primary_account:
        abort(403, description=f"当前系统仅开放教师账号 {primary_account} 登录。")


def _service():
    return KnowledgeBaseService(current_app.config["KNOWLEDGE_ROOT"])


def _archive_catalog():
    return ArchiveCatalogService(current_app.config["KNOWLEDGE_ROOT"])


def _memory():
    return TeacherMemoryService()


def _director():
    llm_service = DashScopeLLMService(current_app.config)
    service = _service()
    return StoryDirectorAgent(
        kb_service=service,
        publish_agent=PublishFormatterAgent(),
        qa_agent=QATutorAgent(llm_service, TavilyWebSearchService(current_app.config)),
        asset_agent=AssetPlannerAgent(LinApiImageService(current_app.config), llm_service),
        memory_service=_memory(),
        config=current_app.config,
    )


def _llm():
    return DashScopeLLMService(current_app.config)


def _list_agent_skills() -> list[dict]:
    web_search_service = TavilyWebSearchService(current_app.config)
    skills = [
        {"name": "TeacherIntentParser", "category": "agents-sdk"},
        {"name": "RetrievalPlanner", "category": "agents-sdk"},
        {"name": "OutlineAgent", "category": "agents-sdk"},
        {"name": "SceneWriterAgent", "category": "agents-sdk"},
        {"name": "SceneRewriter", "category": "agents-sdk"},
        {"name": "QATutorAgent", "category": "local-agent"},
        {"name": "KBRetrieverTool", "category": "local-skill"},
        {"name": "MemoryLoader", "category": "teacher-memory"},
    ]
    if web_search_service.enabled:
        skills.append({"name": "WebSearchTool", "category": "online-tool"})
    return skills


def _teacher():
    teacher_id = (request.headers.get("X-Teacher-Id") or "").strip()
    teacher_account = (request.headers.get("X-Teacher-Account") or "").strip()
    if not teacher_id:
        abort(401, description="教师未登录或登录已失效，请重新登录。")
    if not teacher_id.isdigit():
        abort(401, description="教师身份信息无效，请重新登录。")

    teacher = Teacher.query.get(int(teacher_id))
    if not teacher:
        abort(401, description="当前教师账号不存在，请重新登录。")
    if teacher_account and teacher.account != teacher_account:
        abort(403, description="当前教师身份校验失败，请重新登录。")
    _ensure_primary_teacher_account(teacher.account)
    return teacher


def _serialize_teacher(row: Teacher) -> dict:
    return {
        "id": row.id,
        "name": row.name,
        "account": row.account,
        "title": row.title or "",
    }


def _version_number_for_published_story(draft_id: int, published_story_id: int) -> int:
    rows = (
        StoryPublished.query.filter_by(draft_id=draft_id)
        .order_by(StoryPublished.published_at.asc(), StoryPublished.id.asc())
        .all()
    )
    for index, row in enumerate(rows, start=1):
        if row.id == published_story_id:
            return index
    return len(rows) or 1


def _serialize_student(row: Student) -> dict:
    return {
        "id": row.id,
        "name": row.name,
        "studentNo": row.student_no,
        "gender": row.gender or "",
        "age": row.age,
        "status": row.status or "pending",
        "joinSource": row.join_source or "self_registered",
        "createdAt": row.created_at.isoformat() if row.created_at else None,
        "updatedAt": row.updated_at.isoformat() if row.updated_at else None,
    }


def _teacher_classroom_or_404(classroom_id: int) -> Classroom:
    teacher = _teacher()
    return Classroom.query.filter_by(id=classroom_id, teacher_id=teacher.id).first_or_404()


def _teacher_session_or_404(session_id: int) -> ConversationSession:
    teacher = _teacher()
    return ConversationSession.query.filter_by(id=session_id, teacher_id=teacher.id).first_or_404()


def _teacher_draft_or_404(story_id: int) -> StoryDraft:
    teacher = _teacher()
    return StoryDraft.query.filter_by(id=story_id, teacher_id=teacher.id).first_or_404()


def _teacher_asset_or_404(asset_id: int) -> StoryAsset:
    teacher = _teacher()
    query = StoryAsset.query.filter_by(id=asset_id)
    asset = query.first_or_404()
    if asset.draft_id is not None:
        draft = StoryDraft.query.filter_by(id=asset.draft_id, teacher_id=teacher.id).first()
        if draft:
            return asset
    if asset.published_story_id is not None:
        published = (
            db.session.query(StoryPublished.id)
            .join(StoryDraft, StoryDraft.id == StoryPublished.draft_id)
            .filter(StoryPublished.id == asset.published_story_id, StoryDraft.teacher_id == teacher.id)
            .first()
        )
        if published:
            return asset
    abort(404, description="未找到该素材或当前教师无权访问。")


def _teacher_published_story_or_404(published_story_id: int) -> StoryPublished:
    teacher = _teacher()
    return (
        StoryPublished.query.join(StoryDraft, StoryDraft.id == StoryPublished.draft_id)
        .filter(StoryPublished.id == published_story_id, StoryDraft.teacher_id == teacher.id)
        .first_or_404()
    )


def _normalize_student_status(value: str | None, default: str = "pending") -> str:
    allowed = {"pending", "approved", "rejected"}
    normalized = (value or default).strip().lower()
    return normalized if normalized in allowed else default


def _normalize_student_payload(payload: dict, *, require_name: bool = True, require_student_no: bool = True) -> dict:
    name = (payload.get("name") or "").strip()
    student_no = (payload.get("studentNo") or "").strip()
    gender = (payload.get("gender") or "").strip()
    age_raw = payload.get("age")
    age = None
    if age_raw not in (None, ""):
        try:
            age = int(age_raw)
        except (TypeError, ValueError):
            raise ValueError("年龄必须为数字")
        if age <= 0 or age > 120:
            raise ValueError("年龄需在 1-120 之间")

    if require_name and not name:
        raise ValueError("请输入学生姓名")
    if require_student_no and not student_no:
        raise ValueError("请输入学号")
    if gender and gender not in {"男", "女"}:
        raise ValueError("性别仅支持“男”或“女”")

    return {
        "name": name,
        "student_no": student_no,
        "gender": gender or None,
        "age": age,
    }


def _agent_error_response(exc: Exception, status_code: int = 503):
    return jsonify({"message": str(exc), "errorType": exc.__class__.__name__}), status_code


def _build_story_subtitle(story_payload: dict) -> str:
    if not isinstance(story_payload, dict):
        return ""
    return " · ".join(
        [
            item
            for item in [
                story_payload.get("textbookVersion"),
                story_payload.get("textbookVolume"),
                story_payload.get("chapter") or story_payload.get("theme"),
            ]
            if item
        ]
    )


def _unwrap_story_payload(payload):
    if not isinstance(payload, dict):
        return payload
    nested_story = payload.get("story")
    if isinstance(nested_story, dict) and isinstance(nested_story.get("scenes"), list):
        return nested_story
    return payload


def _draft_story_payload(draft: StoryDraft) -> dict:
    payload = dict(draft.story_json or {})
    payload.setdefault("id", f"draft-{draft.id}")
    payload.setdefault("title", draft.title)
    payload.setdefault("theme", draft.theme)
    payload.setdefault("subject", draft.subject)
    payload.setdefault("textbookVersion", draft.textbook_version or "")
    payload.setdefault("chapter", draft.chapter or "")
    payload.setdefault("section", draft.section or "")
    payload.setdefault("knowledgePoints", draft.knowledge_points or [])
    payload.setdefault("selectedDimensions", draft.selected_dimensions or [])
    payload.setdefault("roles", draft.roles or [])
    payload.setdefault("sourceTemplate", draft.source_template or "")
    payload.setdefault("scenes", payload.get("scenes") or [])
    payload["titleCatalog"] = ensure_story_title_catalog(payload, llm_service=None)
    return payload


def _story_has_renderable_content(draft: StoryDraft) -> bool:
    payload = _draft_story_payload(draft)
    if draft.status == "published":
        return True
    return bool(payload.get("scenes"))


def _serialize_session(row: ConversationSession) -> dict:
    return {
        "id": row.id,
        "type": row.session_type,
        "composerMode": row.composer_mode,
        "title": row.title,
        "subtitle": row.subtitle or "",
        "pinned": bool(row.pinned),
        "draftId": row.draft_id,
        "messages": row.messages_json or [],
        "createdAt": row.created_at.isoformat(),
        "updatedAt": row.updated_at.isoformat(),
    }


def _sync_sessions_for_draft(draft: StoryDraft):
    subtitle = _build_story_subtitle(draft.story_json or {})
    sessions = ConversationSession.query.filter_by(draft_id=draft.id, teacher_id=draft.teacher_id).all()
    for session in sessions:
        session.title = draft.title
        session.subtitle = subtitle
        session.session_type = "story"
        session.composer_mode = "story"


def _ensure_story_session(
    draft: StoryDraft,
    *,
    title: str | None = None,
    subtitle: str | None = None,
    messages: list | None = None,
) -> ConversationSession:
    session = (
        ConversationSession.query.filter_by(draft_id=draft.id, teacher_id=draft.teacher_id)
        .order_by(ConversationSession.updated_at.desc(), ConversationSession.id.desc())
        .first()
    )
    next_title = title or draft.title or "剧本会话"
    next_subtitle = subtitle if subtitle is not None else (_build_story_subtitle(draft.story_json or {}) or draft.theme or "等待生成剧情")

    if session:
        session.title = next_title
        session.subtitle = next_subtitle
        session.session_type = "story"
        session.composer_mode = "story"
        if messages is not None and not (session.messages_json or []):
            session.messages_json = messages
        return session

    session = ConversationSession(
        teacher_id=draft.teacher_id,
        session_type="story",
        composer_mode="story",
        title=next_title,
        subtitle=next_subtitle,
        pinned=bool(draft.pinned),
        draft_id=draft.id,
        messages_json=messages or [],
    )
    db.session.add(session)
    db.session.flush()
    return session


def _bind_session_to_draft(session_id: int | None, draft: StoryDraft) -> ConversationSession:
    if session_id:
        session = ConversationSession.query.filter_by(id=session_id, teacher_id=draft.teacher_id).first()
        if session:
            session.draft_id = draft.id
            session.title = draft.title
            session.subtitle = _build_story_subtitle(draft.story_json or {}) or draft.theme or session.subtitle
            session.session_type = "story"
            session.composer_mode = "story"
            return session
    return _ensure_story_session(draft)


def _delete_draft_with_relations(draft: StoryDraft):
    published_ids = [row.id for row in StoryPublished.query.filter_by(draft_id=draft.id).all()]
    ConversationSession.query.filter_by(draft_id=draft.id, teacher_id=draft.teacher_id).delete(synchronize_session=False)
    StoryAsset.query.filter_by(draft_id=draft.id).delete(synchronize_session=False)
    if published_ids:
        StoryPublishBinding.query.filter(StoryPublishBinding.published_story_id.in_(published_ids)).delete(synchronize_session=False)
        StoryAsset.query.filter(StoryAsset.published_story_id.in_(published_ids)).delete(synchronize_session=False)
        StoryPublished.query.filter(StoryPublished.id.in_(published_ids)).delete(synchronize_session=False)
    db.session.delete(draft)


def _sse_event(event: str, data: dict):
    payload = json.dumps(data, ensure_ascii=False)
    return f"event: {event}\ndata: {payload}\n\n"


def _asset_public_path(file_path: str) -> str:
    if not file_path:
        return ""
    if file_path.startswith("/api/assets/file/"):
        return file_path
    if file_path.startswith(("http://", "https://")):
        localized = _localize_remote_asset(file_path)
        if localized:
            file_path = localized
        else:
            return ""

    candidate = Path(file_path)
    storage_root = Path(current_app.config["STORAGE_ROOT"]).resolve()
    try:
        relative = candidate.resolve().relative_to(storage_root)
    except Exception:
        return file_path
    return f"/api/assets/file/{relative.as_posix()}"


def _localize_remote_asset(file_url: str) -> str:
    storage_root = Path(current_app.config["STORAGE_ROOT"]).resolve() / "generated"
    storage_root.mkdir(parents=True, exist_ok=True)

    suffix = Path(file_url.split("?", 1)[0]).suffix or ".png"
    target = storage_root / f"remote-{hashlib.md5(file_url.encode('utf-8')).hexdigest()[:16]}{suffix}"
    failure_marker = storage_root / f"{target.stem}.failed"
    if target.exists() and target.stat().st_size > 0:
        return str(target)
    if failure_marker.exists():
        return ""

    try:
        response = requests.get(file_url, timeout=(2, 5))
        response.raise_for_status()
        content = response.content
        if not content:
            failure_marker.write_text("empty", encoding="utf-8")
            return ""
        target.write_bytes(content)
        if failure_marker.exists():
            failure_marker.unlink()
        return str(target)
    except requests.RequestException:
        failure_marker.write_text(datetime.utcnow().isoformat(), encoding="utf-8")
        return ""


def _compact_generation_result(result: dict) -> dict:
    if not isinstance(result, dict):
        return {}
    compact = {
        "provider": result.get("provider"),
        "status": result.get("status"),
        "model": result.get("model"),
        "message": result.get("message", ""),
        "detail": result.get("detail", ""),
        "transport": result.get("transport", ""),
    }
    images = result.get("images") or []
    compact_images = []
    for item in images[:3]:
        if isinstance(item, dict):
            compact_item = {key: value for key, value in item.items() if key != "b64_json"}
            if "b64_json" in item:
                compact_item["hasBase64"] = True
            compact_images.append(compact_item)
        else:
            compact_images.append(item)
    compact["images"] = compact_images
    compact["imageCount"] = len(images)
    return compact


def _asset_status_priority(status: str) -> int:
    if status in {"generated", "uploaded"}:
        return 4
    if status == "error":
        return 3
    if status in {"queued", "pending"}:
        return 2
    return 1


def _serialize_asset(row: StoryAsset) -> dict:
    return {
        "id": row.id,
        "draftId": row.draft_id,
        "publishedStoryId": row.published_story_id,
        "sceneId": row.scene_id,
        "assetType": row.asset_type,
        "prompt": row.prompt,
        "filePath": _asset_public_path(row.file_path or ""),
        "status": row.status,
        "meta": row.meta,
    }


def _dedupe_asset_rows(rows: list[StoryAsset]) -> list[StoryAsset]:
    best_by_key = {}
    for row in rows:
        key = (row.scene_id or "none", row.asset_type or "scene")
        current = best_by_key.get(key)
        if not current:
            best_by_key[key] = row
            continue
        current_score = _asset_status_priority(current.status or "")
        next_score = _asset_status_priority(row.status or "")
        if next_score > current_score or (next_score == current_score and (row.id or 0) > (current.id or 0)):
            best_by_key[key] = row
    return sorted(best_by_key.values(), key=lambda item: item.id or 0, reverse=True)


def _asset_rows_by_type(
    asset_type: str,
    *,
    draft_id: int | None = None,
    published_story_id: int | None = None,
) -> list[StoryAsset]:
    query = StoryAsset.query.filter_by(asset_type=asset_type)
    if published_story_id is not None:
        query = query.filter_by(published_story_id=published_story_id)
    elif draft_id is not None:
        query = query.filter_by(draft_id=draft_id)
    else:
        return []
    return [
        row
        for row in query.order_by(StoryAsset.updated_at.desc(), StoryAsset.id.desc()).all()
        if row.file_path and row.status in {"generated", "uploaded"}
    ]


def _scene_assets_payload(*, draft_id: int | None = None, published_story_id: int | None = None) -> list[dict]:
    rows = _asset_rows_by_type("scene", draft_id=draft_id, published_story_id=published_story_id)
    return [_serialize_asset(row) for row in _dedupe_asset_rows(rows)]


def _cover_asset_payload(*, draft_id: int | None = None, published_story_id: int | None = None) -> dict | None:
    rows = _asset_rows_by_type("cover", draft_id=draft_id, published_story_id=published_story_id)
    deduped = _dedupe_asset_rows(rows)
    if not deduped:
        return None
    return _serialize_asset(deduped[0])


def _inject_story_assets(story_json: dict, *, draft_id: int | None = None, published_story_id: int | None = None) -> dict:
    payload = dict(story_json or {})
    publish_assets = dict(payload.get("publishAssets", {}))
    publish_assets["sceneAssets"] = _scene_assets_payload(draft_id=draft_id, published_story_id=published_story_id)
    cover_asset = _cover_asset_payload(draft_id=draft_id, published_story_id=published_story_id)
    if cover_asset:
        publish_assets["coverAsset"] = cover_asset
    payload["publishAssets"] = publish_assets
    return payload


@api_bp.get("/textbooks")
def list_textbooks():
    service = _service()
    return jsonify(service.list_textbooks())


@api_bp.get("/cases/themes")
def list_case_themes():
    service = _service()
    return jsonify(service.list_case_themes())


@api_bp.get("/textbooks/<version>/chapters")
def list_textbook_chapters(version):
    service = _service()
    return jsonify(service.list_chapters(version))


@api_bp.post("/kb/textbook/retrieve")
def retrieve_textbook():
    payload = request.get_json(force=True)
    service = _service()
    result = service.retrieve_textbook(payload)
    return jsonify(result)


@api_bp.post("/kb/case/retrieve")
def retrieve_case():
    payload = request.get_json(force=True)
    service = _service()
    result = service.retrieve_case(payload)
    return jsonify(result)


@api_bp.post("/kb/qa/retrieve")
def retrieve_qa():
    payload = request.get_json(force=True)
    service = _service()
    result = service.retrieve_qa(payload)
    return jsonify(result)


@api_bp.post("/kb/rebuild-index")
def rebuild_index():
    service = _service()
    return jsonify({"status": "ok", "index": service.get_index_summary(), "message": "当前版本使用本地目录实时索引，无需单独重建。"})


@api_bp.get("/kb/status")
def kb_status():
    service = _service()
    return jsonify(service.get_index_summary())


@api_bp.get("/agent/skills")
def list_agent_skills():
    return jsonify(_list_agent_skills())


@api_bp.get("/sessions")
def list_sessions():
    teacher = _teacher()
    rows = (
        ConversationSession.query.filter_by(teacher_id=teacher.id)
        .order_by(ConversationSession.pinned.desc(), ConversationSession.updated_at.desc())
        .all()
    )
    return jsonify([_serialize_session(row) for row in rows])


@api_bp.post("/auth/teacher/login")
def teacher_login():
    payload = request.get_json(force=True) or {}
    account = (payload.get("account") or "").strip()
    password = payload.get("password") or ""

    if not account or not password:
        return jsonify({"message": "请输入账号和密码"}), 400

    _ensure_primary_teacher_account(account)
    teacher = Teacher.query.filter_by(account=account).first()
    if not teacher or teacher.password != password:
        return jsonify({"message": "账号或密码错误"}), 401

    return jsonify({"message": "登录成功", "teacher": _serialize_teacher(teacher)})


@api_bp.post("/sessions")
def create_session():
    teacher = _teacher()
    payload = request.get_json(force=True) or {}
    session_type = payload.get("type") or "qa"
    composer_mode = payload.get("composerMode") or ("story" if session_type == "story" else "qa")
    draft_id = payload.get("draftId")
    if draft_id:
        draft = StoryDraft.query.filter_by(id=draft_id, teacher_id=teacher.id).first_or_404()
        row = _ensure_story_session(
            draft,
            title=payload.get("title"),
            subtitle=payload.get("subtitle"),
            messages=payload.get("messages") or [],
        )
        db.session.commit()
        return jsonify({"message": "会话已创建", "session": _serialize_session(row)})
    title = payload.get("title") or ("新剧本会话" if session_type == "story" else "新问答会话")
    subtitle = payload.get("subtitle") or ("等待生成剧情" if composer_mode == "story" else "等待提问")
    row = ConversationSession(
        teacher_id=teacher.id,
        session_type=session_type,
        composer_mode=composer_mode,
        title=title,
        subtitle=subtitle,
        pinned=bool(payload.get("pinned", False)),
        draft_id=draft_id,
        messages_json=payload.get("messages") or [],
    )
    db.session.add(row)
    db.session.commit()
    return jsonify({"message": "会话已创建", "session": _serialize_session(row)})


@api_bp.put("/sessions/<int:session_id>")
def update_session(session_id):
    row = _teacher_session_or_404(session_id)
    payload = request.get_json(force=True) or {}

    if "type" in payload:
        row.session_type = payload.get("type") or row.session_type
    if "composerMode" in payload:
        row.composer_mode = payload.get("composerMode") or row.composer_mode
    if "title" in payload:
        row.title = payload.get("title") or row.title
    if "subtitle" in payload:
        row.subtitle = payload.get("subtitle") or ""
    if "pinned" in payload:
        row.pinned = bool(payload.get("pinned"))
    if "messages" in payload:
        row.messages_json = payload.get("messages") or []
    if "draftId" in payload:
        row.draft_id = payload.get("draftId")

    if row.draft_id:
        draft = StoryDraft.query.get(row.draft_id)
        if draft and draft.teacher_id == row.teacher_id and "title" in payload:
            story_payload = dict(draft.story_json or {})
            draft.title = row.title
            story_payload["title"] = row.title
            draft.story_json = story_payload
            if not row.subtitle:
                row.subtitle = _build_story_subtitle(story_payload)
            row.session_type = "story"
            if row.composer_mode not in {"story", "qa"}:
                row.composer_mode = "story"

    db.session.commit()
    return jsonify({"message": "会话已更新", "session": _serialize_session(row)})


@api_bp.delete("/sessions/<int:session_id>")
def delete_session(session_id):
    row = _teacher_session_or_404(session_id)
    draft_id = row.draft_id
    if draft_id:
        draft = StoryDraft.query.get(draft_id)
        if draft:
            try:
                _delete_draft_with_relations(draft)
                db.session.commit()
            except IntegrityError:
                db.session.rollback()
                return (
                    jsonify(
                        {
                            "message": "该会话关联的已发布作品已产生学生作答记录，当前不能直接删除。请保留该会话，或先处理学生作答数据后再删除。"
                        }
                    ),
                    409,
                )
            return jsonify({"message": "会话已删除", "deletedSessionId": session_id, "deletedDraftId": draft_id})

    db.session.delete(row)
    db.session.commit()
    return jsonify({"message": "会话已删除", "deletedSessionId": session_id})


@api_bp.post("/stories/generate-from-kb")
def generate_story():
    teacher = _teacher()
    payload = request.get_json(force=True)
    try:
        agent_result = _director().chat({**payload, "mode": "generate_story", "teacherId": teacher.id})
    except RuntimeError as exc:
        return _agent_error_response(exc)
    story_payload = agent_result["result"]

    draft = StoryDraft(
        title=story_payload["title"],
        theme=story_payload["theme"],
        subject=story_payload["subject"],
        status="draft",
        teacher_id=teacher.id,
        textbook_version=story_payload.get("textbookVersion"),
        chapter=story_payload.get("chapter"),
        section=story_payload.get("section"),
        knowledge_points=story_payload.get("knowledgePoints"),
        selected_dimensions=story_payload.get("selectedDimensions"),
        roles=story_payload.get("roles"),
        source_template=story_payload.get("sourceTemplate"),
        story_json=story_payload,
    )
    db.session.add(draft)
    db.session.flush()
    session = _bind_session_to_draft(payload.get("sessionId"), draft)
    db.session.commit()
    return jsonify({"draftId": draft.id, "sessionId": session.id, "story": story_payload, "agent": agent_result})


@api_bp.get("/stories")
def list_stories():
    teacher = _teacher()
    include_incomplete = request.args.get("includeIncomplete", "").strip().lower() in {"1", "true", "yes"}
    story_sessions = (
        ConversationSession.query.filter(ConversationSession.teacher_id == teacher.id, ConversationSession.draft_id.isnot(None))
        .order_by(ConversationSession.pinned.desc(), ConversationSession.updated_at.desc(), ConversationSession.id.desc())
        .all()
    )
    draft_ids = [row.draft_id for row in story_sessions if row.draft_id]

    orphan_query = StoryDraft.query.filter_by(teacher_id=teacher.id)
    if draft_ids:
        orphan_query = orphan_query.filter(~StoryDraft.id.in_(draft_ids))
    orphan_drafts = orphan_query.order_by(StoryDraft.pinned.desc(), StoryDraft.updated_at.desc(), StoryDraft.id.desc()).all()
    created_session = False
    for draft in orphan_drafts:
        _ensure_story_session(draft)
        created_session = True
    if created_session:
        db.session.commit()
        return list_stories()

    if not draft_ids:
        return jsonify([])

    draft_map = {row.id: row for row in StoryDraft.query.filter(StoryDraft.id.in_(draft_ids)).all()}
    published_rows = (
        StoryPublished.query.filter(StoryPublished.draft_id.in_(draft_ids))
        .order_by(StoryPublished.published_at.desc(), StoryPublished.id.desc())
        .all()
    )
    latest_published_by_draft = {}
    published_count_by_draft = {}
    for row in published_rows:
        latest_published_by_draft.setdefault(row.draft_id, row)
        published_count_by_draft[row.draft_id] = published_count_by_draft.get(row.draft_id, 0) + 1
    items = []
    for session in story_sessions:
        draft = draft_map.get(session.draft_id)
        if not draft:
            continue
        if not include_incomplete and not _story_has_renderable_content(draft):
            continue
        story_payload = _draft_story_payload(draft)
        latest_published = latest_published_by_draft.get(draft.id)
        publish_assets = (latest_published.story_json or {}).get("publishAssets", {}) if latest_published else {}
        preview_link = publish_assets.get("shareLink") if isinstance(publish_assets, dict) else None
        if latest_published and not preview_link:
            preview_link = f"/student/published/{latest_published.id}"
        latest_version_number = _version_number_for_published_story(draft.id, latest_published.id) if latest_published else 0
        items.append(
            {
                "id": draft.id,
                "sessionId": session.id,
                "title": session.title or draft.title,
                "theme": draft.theme,
                "subject": draft.subject,
                "status": draft.status,
                "textbookVersion": draft.textbook_version,
                "textbookVolume": story_payload.get("textbookVolume", ""),
                "chapter": draft.chapter,
                "section": draft.section,
                "pinned": bool(session.pinned or draft.pinned),
                "sceneCount": len(story_payload.get("scenes") or []),
                "updatedAt": max(session.updated_at, draft.updated_at).isoformat(),
                "publishedStoryId": latest_published.id if latest_published else None,
                "previewLink": preview_link,
                "latestVersionNumber": latest_version_number,
                "publishedVersionCount": published_count_by_draft.get(draft.id, 0),
            }
        )
    return jsonify(items)


@api_bp.get("/stories/<int:story_id>")
def get_story(story_id):
    draft = _teacher_draft_or_404(story_id)
    story_payload = _draft_story_payload(draft)
    refreshed_story = _director().runtime.refresh_verification(story_payload)
    if refreshed_story != draft.story_json:
        draft.story_json = refreshed_story
        db.session.commit()
    return jsonify({"id": draft.id, "story": refreshed_story, "status": draft.status, "pinned": bool(draft.pinned)})


@api_bp.put("/stories/<int:story_id>")
def update_story(story_id):
    draft = _teacher_draft_or_404(story_id)
    payload = request.get_json(force=True)
    story = _unwrap_story_payload(payload.get("story", payload))
    previous_story = dict(draft.story_json)
    draft.title = story.get("title", draft.title)
    draft.theme = story.get("theme", draft.theme)
    draft.subject = story.get("subject", draft.subject)
    draft.textbook_version = story.get("textbookVersion", draft.textbook_version)
    draft.chapter = story.get("chapter", draft.chapter)
    draft.section = story.get("section", draft.section)
    draft.knowledge_points = story.get("knowledgePoints", draft.knowledge_points)
    draft.selected_dimensions = story.get("selectedDimensions", draft.selected_dimensions)
    draft.roles = story.get("roles", draft.roles)
    if "pinned" in story:
        draft.pinned = bool(story.get("pinned"))
    story["titleCatalog"] = ensure_story_title_catalog(story, llm_service=None)
    draft.story_json = story
    _sync_sessions_for_draft(draft)
    db.session.commit()
    _memory().record_manual_edit(draft.teacher_id, previous_story, story)
    return jsonify({"message": "草稿已更新", "story": draft.story_json, "pinned": bool(draft.pinned)})


@api_bp.post("/stories/<int:story_id>/title-catalog/generate")
def generate_story_title_catalog_route(story_id):
    draft = _teacher_draft_or_404(story_id)
    story_payload = _draft_story_payload(draft)
    generated = generate_story_title_catalog(story_payload, llm_service=_llm())
    story_payload["titleCatalog"] = generated
    draft.story_json = story_payload
    _sync_sessions_for_draft(draft)
    db.session.commit()
    return jsonify({"message": "剧情称号包已生成", "story": draft.story_json, "titleCatalog": generated})


@api_bp.post("/stories/<int:story_id>/regenerate-scene")
def regenerate_scene(story_id):
    draft = _teacher_draft_or_404(story_id)
    payload = request.get_json(force=True)
    scene_id = payload["sceneId"]
    current_story = _unwrap_story_payload(payload.get("story")) if isinstance(payload.get("story"), dict) else draft.story_json
    try:
        result = _director().regenerate_scene(current_story, scene_id, {**payload, "teacherId": draft.teacher_id})
    except RuntimeError as exc:
        return _agent_error_response(exc)
    story_payload = result["result"]
    draft.story_json = story_payload
    _sync_sessions_for_draft(draft)
    db.session.commit()
    return jsonify({"message": "节点已重生成", "story": story_payload, "agent": result})


@api_bp.post("/stories/<int:story_id>/publish")
def publish_story(story_id):
    teacher = _teacher()
    draft = StoryDraft.query.filter_by(id=story_id, teacher_id=teacher.id).first_or_404()
    payload = request.get_json(force=True)
    classroom_ids = payload.get("classroomIds", [])
    classrooms = (
        Classroom.query.filter(Classroom.teacher_id == teacher.id, Classroom.id.in_(classroom_ids)).all()
        if classroom_ids
        else []
    )
    if classroom_ids and len(classrooms) != len(set(classroom_ids)):
        abort(404, description="存在无效班级或当前教师无权发布到所选班级。")
    classroom_codes = [item.class_code for item in classrooms]
    try:
        published_payload = _director().publish(
            _draft_story_payload(draft),
            classroom_ids,
            classroom_codes=classroom_codes,
            fallback_id=f"draft-{draft.id}",
        )
    except ValueError as exc:
        return jsonify({"message": str(exc)}), 400
    published_payload["titleCatalog"] = ensure_story_title_catalog(published_payload, llm_service=None)
    published_payload["publishAssets"]["classCode"] = classroom_codes[0] if classroom_codes else "待绑定"
    published_payload["publishAssets"]["classCodes"] = classroom_codes

    published = StoryPublished(
        draft_id=draft.id,
        title=published_payload["title"],
        status="published",
        story_json=published_payload,
    )
    draft.status = "published"
    db.session.add(published)
    db.session.flush()

    replaced_classroom_names = []
    for classroom_id in classroom_ids:
        replaced_bindings = (
            StoryPublishBinding.query.join(StoryPublished, StoryPublished.id == StoryPublishBinding.published_story_id)
            .filter(
                StoryPublishBinding.classroom_id == classroom_id,
                StoryPublishBinding.status == "active",
                StoryPublished.draft_id == draft.id,
            )
            .all()
        )
        if replaced_bindings:
            classroom = next((item for item in classrooms if item.id == classroom_id), None)
            if classroom:
                replaced_classroom_names.append(classroom.name)
            for binding in replaced_bindings:
                binding.status = "archived"
        db.session.add(StoryPublishBinding(published_story_id=published.id, classroom_id=classroom_id, status="active"))

    draft_assets = StoryAsset.query.filter_by(draft_id=draft.id).order_by(StoryAsset.updated_at.desc(), StoryAsset.id.desc()).all()
    for asset in _dedupe_asset_rows(draft_assets):
        if not asset.file_path or asset.status not in {"generated", "uploaded"}:
            continue
        db.session.add(
            StoryAsset(
                draft_id=draft.id,
                published_story_id=published.id,
                scene_id=asset.scene_id,
                asset_type=asset.asset_type,
                prompt=asset.prompt,
                file_path=asset.file_path,
                status=asset.status,
                meta=asset.meta,
            )
        )

    published_story_json = dict(published.story_json)
    publish_assets = dict(published_story_json.get("publishAssets", {}))
    publish_assets["shareLink"] = f"/student/published/{published.id}"
    publish_assets["versionNumber"] = _version_number_for_published_story(draft.id, published.id)
    published_story_json["publishAssets"] = publish_assets
    published.story_json = _inject_story_assets(published_story_json, published_story_id=published.id)
    db.session.commit()
    _memory().record_publish(draft.teacher_id, published.story_json, classroom_codes)
    version_number = publish_assets["versionNumber"]
    if replaced_classroom_names:
        message = f"已更新投放，当前版本 v{version_number}"
    else:
        message = f"剧本已发布，当前版本 v{version_number}"
    return jsonify(
        {
            "message": message,
            "publishedStoryId": published.id,
            "story": published.story_json,
            "versionNumber": version_number,
            "replacedClassrooms": replaced_classroom_names,
        }
    )


@api_bp.get("/stories/<int:story_id>/versions")
def list_story_versions(story_id):
    draft = _teacher_draft_or_404(story_id)
    published_rows = (
        StoryPublished.query.filter_by(draft_id=draft.id)
        .order_by(StoryPublished.published_at.asc(), StoryPublished.id.asc())
        .all()
    )
    published_ids = [row.id for row in published_rows]
    binding_rows = (
        StoryPublishBinding.query.filter(StoryPublishBinding.published_story_id.in_(published_ids))
        .order_by(StoryPublishBinding.updated_at.desc(), StoryPublishBinding.id.desc())
        .all()
        if published_ids
        else []
    )
    classroom_ids = sorted({row.classroom_id for row in binding_rows})
    classrooms = {row.id: row for row in Classroom.query.filter(Classroom.id.in_(classroom_ids)).all()} if classroom_ids else {}
    bindings_by_published = {}
    for row in binding_rows:
        bindings_by_published.setdefault(row.published_story_id, []).append(row)

    versions = []
    for index, published in enumerate(published_rows, start=1):
        publish_assets = (published.story_json or {}).get("publishAssets", {}) if isinstance(published.story_json, dict) else {}
        preview_link = publish_assets.get("shareLink") if isinstance(publish_assets, dict) else None
        if not preview_link:
            preview_link = f"/student/published/{published.id}"
        targets = []
        for binding in bindings_by_published.get(published.id, []):
            classroom = classrooms.get(binding.classroom_id)
            targets.append(
                {
                    "classroomId": binding.classroom_id,
                    "classroomName": classroom.name if classroom else f"班级 {binding.classroom_id}",
                    "classCode": classroom.class_code if classroom else "",
                    "status": binding.status,
                    "bindingId": binding.id,
                    "updatedAt": binding.updated_at.isoformat() if binding.updated_at else None,
                }
            )
        targets.sort(key=lambda item: (item["status"] != "active", item["classroomName"]))
        versions.append(
            {
                "publishedStoryId": published.id,
                "versionNumber": index,
                "title": published.title,
                "status": published.status,
                "publishedAt": published.published_at.isoformat() if published.published_at else None,
                "previewLink": preview_link,
                "classroomTargets": targets,
                "activeClassroomCount": sum(1 for item in targets if item["status"] == "active"),
            }
        )

    versions.reverse()
    return jsonify(
        {
            "storyId": draft.id,
            "title": draft.title,
            "status": draft.status,
            "versionCount": len(versions),
            "versions": versions,
        }
    )


@api_bp.post("/stories/<int:story_id>/duplicate")
def duplicate_story(story_id):
    draft = _teacher_draft_or_404(story_id)
    payload = duplicate_draft_payload(_draft_story_payload(draft), fallback_id=f"draft-{draft.id}")
    cloned = StoryDraft(
        title=payload.get("title") or draft.title,
        theme=payload.get("theme") or draft.theme,
        subject=payload.get("subject") or draft.subject,
        status="draft",
        teacher_id=draft.teacher_id,
        textbook_version=payload.get("textbookVersion"),
        chapter=payload.get("chapter"),
        section=payload.get("section"),
        knowledge_points=payload.get("knowledgePoints"),
        selected_dimensions=payload.get("selectedDimensions"),
        roles=payload.get("roles"),
        source_template=payload.get("sourceTemplate"),
        story_json=payload,
    )
    db.session.add(cloned)
    db.session.flush()
    session = _ensure_story_session(cloned)
    db.session.commit()
    return jsonify({"message": "剧本已复制", "draftId": cloned.id, "sessionId": session.id, "story": cloned.story_json})


@api_bp.post("/stories/<int:story_id>/archive")
def archive_story(story_id):
    draft = _teacher_draft_or_404(story_id)
    published_rows = StoryPublished.query.filter_by(draft_id=draft.id).all()

    for published in published_rows:
        published.status = "archived"
        story_json = dict(published.story_json or {})
        story_json["status"] = "archived"
        published.story_json = story_json

    StoryPublishBinding.query.filter(
        StoryPublishBinding.published_story_id.in_([row.id for row in published_rows])
    ).update({"status": "archived"}, synchronize_session=False)

    draft.status = "archived"
    draft_story = dict(draft.story_json or {})
    draft_story["status"] = "archived"
    draft.story_json = draft_story

    db.session.commit()
    return jsonify({"message": "剧本已下架", "archivedDraftId": draft.id})


@api_bp.post("/stories/<int:story_id>/restore")
def restore_story(story_id):
    draft = _teacher_draft_or_404(story_id)
    published_rows = StoryPublished.query.filter_by(draft_id=draft.id).all()
    if not published_rows:
        return jsonify({"message": "该剧本尚未发布过，无法直接重新上架"}), 400

    for published in published_rows:
        published.status = "published"
        story_json = dict(published.story_json or {})
        story_json["status"] = "published"
        published.story_json = story_json

    binding_rows = (
        StoryPublishBinding.query.filter(StoryPublishBinding.published_story_id.in_([row.id for row in published_rows]))
        .order_by(StoryPublishBinding.updated_at.desc(), StoryPublishBinding.id.desc())
        .all()
    )
    latest_binding_by_classroom = {}
    for binding in binding_rows:
        latest_binding_by_classroom.setdefault(binding.classroom_id, binding.id)
    for binding in binding_rows:
        binding.status = "active" if latest_binding_by_classroom.get(binding.classroom_id) == binding.id else "archived"

    draft.status = "published"
    draft_story = dict(draft.story_json or {})
    draft_story["status"] = "published"
    draft.story_json = draft_story

    db.session.commit()
    return jsonify({"message": "剧本已重新上架", "restoredDraftId": draft.id})


@api_bp.delete("/stories/<int:story_id>")
def delete_story(story_id):
    draft = _teacher_draft_or_404(story_id)
    _delete_draft_with_relations(draft)
    db.session.commit()
    return jsonify({"message": "草稿已删除", "deletedDraftId": story_id})


@api_bp.post("/classes")
def create_classroom():
    payload = request.get_json(force=True)
    teacher = _teacher()
    code = payload.get("classCode") or f"SY{int(datetime.utcnow().timestamp())}"[-6:]
    classroom = Classroom(name=payload["name"], class_code=code, status="active", teacher_id=teacher.id, meta=payload.get("meta", {}))
    db.session.add(classroom)
    db.session.commit()
    return jsonify({"message": "班级已创建", "classroom": {"id": classroom.id, "name": classroom.name, "classCode": classroom.class_code}})


@api_bp.get("/classes")
def list_classes():
    teacher = _teacher()
    rows = (
        db.session.query(
            Classroom.id,
            Classroom.name,
            Classroom.class_code,
            Classroom.status,
            db.func.count(Student.id).label("student_count"),
        )
        .filter(Classroom.teacher_id == teacher.id)
        .outerjoin(Student, Student.classroom_id == Classroom.id)
        .group_by(Classroom.id, Classroom.name, Classroom.class_code, Classroom.status)
        .order_by(Classroom.id.asc())
        .all()
    )
    return jsonify(
        [
            {
                "id": row.id,
                "name": row.name,
                "classCode": row.class_code,
                "status": row.status,
                "studentCount": row.student_count,
            }
            for row in rows
        ]
    )


@api_bp.put("/classes/<int:classroom_id>")
def update_classroom(classroom_id):
    classroom = _teacher_classroom_or_404(classroom_id)
    payload = request.get_json(force=True)
    name = (payload.get("name") or "").strip()
    class_code = (payload.get("classCode") or classroom.class_code).strip().upper()

    if not name:
        return jsonify({"message": "请输入班级名称"}), 400
    if not class_code:
        return jsonify({"message": "请输入班级码"}), 400

    duplicate = Classroom.query.filter(Classroom.id != classroom.id, Classroom.class_code == class_code).first()
    if duplicate:
        return jsonify({"message": "班级码已存在，请更换"}), 400

    classroom.name = name
    classroom.class_code = class_code
    db.session.commit()
    return jsonify({"message": "班级已更新", "classroom": {"id": classroom.id, "name": classroom.name, "classCode": classroom.class_code}})


@api_bp.delete("/classes/<int:classroom_id>")
def delete_classroom(classroom_id):
    classroom = _teacher_classroom_or_404(classroom_id)
    student_count = Student.query.filter_by(classroom_id=classroom.id).count()
    binding_count = StoryPublishBinding.query.filter_by(classroom_id=classroom.id, status="active").count()
    attempt_count = StudentAttempt.query.filter_by(classroom_id=classroom.id).count()

    if student_count > 0:
        return jsonify({"message": "该班级下仍有学生，请先清空学生后再删除班级"}), 400
    if binding_count > 0 or attempt_count > 0:
        return jsonify({"message": "该班级已有关联剧本或学习记录，暂不支持直接删除"}), 400

    db.session.delete(classroom)
    db.session.commit()
    return jsonify({"message": "班级已删除", "deletedClassroomId": classroom_id})


@api_bp.post("/classes/join")
def join_classroom():
    payload = request.get_json(force=True)
    room = Classroom.query.filter_by(class_code=payload["classCode"]).first()
    if not room:
        return jsonify({"message": "班级码不存在"}), 404
    mode = payload.get("mode") or "register"
    try:
        student_payload = _normalize_student_payload(payload, require_name=mode != "join", require_student_no=True)
    except ValueError as exc:
        return jsonify({"message": str(exc)}), 400

    name = student_payload["name"]
    student_no = student_payload["student_no"]

    if mode == "join":
        student = Student.query.filter_by(student_no=student_no, classroom_id=room.id).first()
        if not student:
            return jsonify({"message": "未找到该学号对应的学生，请先注册"}), 404
        if student.status == "pending":
            return jsonify({"message": "你的入班申请还在等待老师审批"}), 403
        if student.status == "rejected":
            return jsonify({"message": "你的入班申请已被拒绝，请联系老师重新处理"}), 403
    else:
        student = Student.query.filter_by(student_no=student_no, classroom_id=room.id).first()
        if not student:
            student = Student(
                name=name,
                student_no=student_no,
                gender=student_payload["gender"],
                age=student_payload["age"],
                classroom_id=room.id,
                status="pending",
                join_source="self_registered",
            )
            db.session.add(student)
            db.session.commit()
            return jsonify(
                {
                    "message": "注册申请已提交，请等待老师同意后再加入班级",
                    "requiresApproval": True,
                    "student": _serialize_student(student),
                    "classroom": {"id": room.id, "name": room.name},
                }
            ), 202
        if student.status == "approved":
            student.name = name
            student.gender = student_payload["gender"]
            student.age = student_payload["age"]
            db.session.commit()
        else:
            student.name = name
            student.gender = student_payload["gender"]
            student.age = student_payload["age"]
            student.status = "pending"
            db.session.commit()
            return jsonify(
                {
                    "message": "注册申请已更新，请等待老师审批",
                    "requiresApproval": True,
                    "student": _serialize_student(student),
                    "classroom": {"id": room.id, "name": room.name},
                }
            ), 202
    return jsonify(
        {
            "message": "加入班级成功",
            "student": _serialize_student(student),
            "classroom": {"id": room.id, "name": room.name},
        }
    )


@api_bp.get("/classes/<int:classroom_id>/stories")
def classroom_stories(classroom_id):
    bindings = StoryPublishBinding.query.filter_by(classroom_id=classroom_id, status="active").all()
    items = []
    for binding in bindings:
        published = StoryPublished.query.get(binding.published_story_id)
        if published:
            story_json = _inject_story_assets(published.story_json, published_story_id=published.id)
            items.append({"id": published.id, "title": published.title, "story": story_json, "publishedAt": published.published_at.isoformat()})
    return jsonify(items)


@api_bp.get("/published/<int:published_id>")
def get_published_story(published_id):
    published = StoryPublished.query.get_or_404(published_id)
    story_json = _inject_story_assets(published.story_json, published_story_id=published.id)
    return jsonify(
        {
            **story_json,
            "id": published.id,
            "story": story_json,
            "publishedAt": published.published_at.isoformat(),
        }
    )


@api_bp.get("/classes/<int:classroom_id>/students")
def classroom_students(classroom_id):
    classroom = _teacher_classroom_or_404(classroom_id)
    rows = Student.query.filter_by(classroom_id=classroom.id).order_by(
        db.case((Student.status == "pending", 0), (Student.status == "approved", 1), else_=2),
        Student.id.asc(),
    ).all()
    return jsonify([_serialize_student(row) for row in rows])


@api_bp.post("/classes/<int:classroom_id>/students")
def create_classroom_student(classroom_id):
    classroom = _teacher_classroom_or_404(classroom_id)
    payload = request.get_json(force=True)
    try:
        student_payload = _normalize_student_payload(payload, require_name=True, require_student_no=True)
    except ValueError as exc:
        return jsonify({"message": str(exc)}), 400

    duplicate = Student.query.filter_by(classroom_id=classroom.id, student_no=student_payload["student_no"]).first()
    if duplicate:
        return jsonify({"message": "该学号已存在，请勿重复创建"}), 400

    student = Student(
        name=student_payload["name"],
        student_no=student_payload["student_no"],
        gender=student_payload["gender"],
        age=student_payload["age"],
        classroom_id=classroom.id,
        status=_normalize_student_status(payload.get("status"), default="approved"),
        join_source="teacher_added",
    )
    db.session.add(student)
    db.session.commit()
    return jsonify({"message": "学生已添加", "student": _serialize_student(student)})


@api_bp.put("/classes/<int:classroom_id>/students/<int:student_id>")
def update_classroom_student(classroom_id, student_id):
    classroom = _teacher_classroom_or_404(classroom_id)
    student = Student.query.filter_by(id=student_id, classroom_id=classroom.id).first_or_404()
    payload = request.get_json(force=True)
    try:
        student_payload = _normalize_student_payload(payload, require_name=True, require_student_no=True)
    except ValueError as exc:
        return jsonify({"message": str(exc)}), 400

    duplicate = Student.query.filter(
        Student.id != student.id,
        Student.classroom_id == classroom.id,
        Student.student_no == student_payload["student_no"],
    ).first()
    if duplicate:
        return jsonify({"message": "该学号已被其他学生使用"}), 400

    student.name = student_payload["name"]
    student.student_no = student_payload["student_no"]
    student.gender = student_payload["gender"]
    student.age = student_payload["age"]
    student.status = _normalize_student_status(payload.get("status"), default=student.status or "approved")
    db.session.commit()
    return jsonify({"message": "学生信息已更新", "student": _serialize_student(student)})


@api_bp.delete("/classes/<int:classroom_id>/students/<int:student_id>")
def delete_classroom_student(classroom_id, student_id):
    classroom = _teacher_classroom_or_404(classroom_id)
    student = Student.query.filter_by(id=student_id, classroom_id=classroom.id).first_or_404()
    attempt_count = StudentAttempt.query.filter_by(student_id=student.id).count()
    if attempt_count > 0:
        return jsonify({"message": "该学生已有闯关记录，暂不支持直接删除"}), 400
    db.session.delete(student)
    db.session.commit()
    return jsonify({"message": "学生已删除", "deletedStudentId": student_id})


@api_bp.post("/classes/<int:classroom_id>/students/<int:student_id>/approve")
def approve_classroom_student(classroom_id, student_id):
    classroom = _teacher_classroom_or_404(classroom_id)
    student = Student.query.filter_by(id=student_id, classroom_id=classroom.id).first_or_404()
    student.status = "approved"
    db.session.commit()
    return jsonify({"message": "已同意学生入班", "student": _serialize_student(student)})


@api_bp.post("/classes/<int:classroom_id>/students/<int:student_id>/reject")
def reject_classroom_student(classroom_id, student_id):
    classroom = _teacher_classroom_or_404(classroom_id)
    student = Student.query.filter_by(id=student_id, classroom_id=classroom.id).first_or_404()
    student.status = "rejected"
    db.session.commit()
    return jsonify({"message": "已拒绝学生入班", "student": _serialize_student(student)})


@api_bp.get("/analytics/classes")
def analytics_classes():
    teacher = _teacher()
    return jsonify(build_analytics_classroom_options(teacher.id))


@api_bp.get("/analytics/overview")
def analytics_overview():
    teacher = _teacher()
    range_key = request.args.get("range", "7d")
    granularity = request.args.get("granularity", "day")
    return jsonify(build_analytics_overview(range_key, granularity, teacher.id))


@api_bp.get("/analytics/classroom/<int:classroom_id>/stories")
def analytics_classroom_stories(classroom_id):
    _teacher_classroom_or_404(classroom_id)
    return jsonify(build_classroom_story_options(classroom_id))


@api_bp.post("/attempts")
def create_attempt():
    payload = request.get_json(force=True)
    story = StoryPublished.query.get_or_404(payload["storyPublishedId"])
    student = Student.query.get_or_404(payload["studentId"])

    attempt = StudentAttempt(
        student_id=student.id,
        story_published_id=story.id,
        classroom_id=payload["classroomId"],
        team=payload["team"],
        science_correct=payload["scienceCorrect"],
        science_total=payload["scienceTotal"],
        spirit_scores=payload["spiritScores"],
        title=payload["title"],
        result_summary=payload.get("resultSummary"),
        status="completed",
        completed_at=datetime.utcnow(),
    )
    db.session.add(attempt)
    db.session.flush()

    for index, answer in enumerate(payload.get("answers", []), start=1):
        db.session.add(
            StudentAttemptAnswer(
                attempt_id=attempt.id,
                scene_id=answer["sceneId"],
                scene_title=answer["sceneTitle"],
                option_id=answer["optionId"],
                option_label=answer["optionLabel"],
                correct=answer.get("correct"),
                result_text=answer.get("resultText"),
                spirit_delta=answer.get("spiritDelta"),
                answer_order=index,
            )
        )

    db.session.commit()
    return jsonify({"message": "挑战结果已保存", "attemptId": attempt.id})


@api_bp.get("/attempts/<int:attempt_id>")
def get_attempt(attempt_id):
    attempt = StudentAttempt.query.get_or_404(attempt_id)
    story = StoryPublished.query.get(attempt.story_published_id)
    story_catalog = (story.story_json or {}).get("titleCatalog") if story else None
    title_meta = resolve_title_result_with_override(attempt.science_correct, attempt.science_total, attempt.spirit_scores or {}, attempt.title, catalog=story_catalog)
    answers = StudentAttemptAnswer.query.filter_by(attempt_id=attempt.id).order_by(StudentAttemptAnswer.answer_order.asc()).all()
    return jsonify(
        {
            "id": attempt.id,
            "studentId": attempt.student_id,
            "storyId": attempt.story_published_id,
            "storyTitle": story.title if story else f"剧情 {attempt.story_published_id}",
            "team": attempt.team,
            "scienceCorrect": attempt.science_correct,
            "scienceTotal": attempt.science_total,
            "spiritScores": attempt.spirit_scores,
            "title": attempt.title or title_meta["title"],
            "titleKey": title_meta["key"],
            "titleMeta": title_meta,
            "summary": attempt.result_summary,
            "answers": [
                {
                    "sceneId": item.scene_id,
                    "sceneTitle": item.scene_title,
                    "optionId": item.option_id,
                    "optionLabel": item.option_label,
                    "correct": item.correct,
                    "resultText": item.result_text,
                    "spiritDelta": item.spirit_delta,
                }
                for item in answers
            ],
        }
    )


@api_bp.get("/analytics/story/<int:story_id>")
def analytics_story(story_id):
    _teacher_published_story_or_404(story_id)
    return jsonify(build_story_analytics(story_id))


@api_bp.get("/analytics/classroom/<int:classroom_id>")
def analytics_classroom(classroom_id):
    _teacher_classroom_or_404(classroom_id)
    range_key = request.args.get("range", "7d")
    granularity = request.args.get("granularity", "day")
    return jsonify(build_classroom_analytics(classroom_id, range_key, granularity))


@api_bp.get("/analytics/draft/<int:draft_id>")
def analytics_draft(draft_id):
    _teacher_draft_or_404(draft_id)
    classroom_id = request.args.get("classroomId", type=int)
    if classroom_id is not None:
        _teacher_classroom_or_404(classroom_id)
    range_key = request.args.get("range", "7d")
    granularity = request.args.get("granularity", "day")
    return jsonify(build_draft_story_analytics(draft_id, classroom_id=classroom_id, range_key=range_key, granularity=granularity))


@api_bp.get("/analytics/student/<int:student_id>")
def analytics_student(student_id):
    return jsonify(build_student_analytics(student_id))


@api_bp.get("/archive")
def list_archive():
    return jsonify(_archive_catalog().list_entries())


@api_bp.post("/assets/generate")
def generate_assets():
    teacher = _teacher()
    payload = request.get_json(force=True)
    draft_id = payload.get("draftId")
    prompts = payload.get("prompts", [])
    if not prompts and draft_id:
        draft = StoryDraft.query.filter_by(id=draft_id, teacher_id=teacher.id).first_or_404()
        plan = _director().plan_assets(draft_id, draft.story_json, draft.story_json)
        prompts = plan["tasks"]
    created = []
    for item in prompts:
        asset_type = item.get("assetType", "scene")
        existing = None
        if draft_id and item.get("sceneId"):
            existing = (
                StoryAsset.query.filter_by(draft_id=draft_id, scene_id=item.get("sceneId"), asset_type=asset_type)
                .order_by(StoryAsset.id.desc())
                .first()
            )
        if existing:
            existing.prompt = item.get("prompt")
            existing.meta = {**(existing.meta or {}), **(item.get("meta", {}) or {})}
            if existing.status not in {"generated", "uploaded"}:
                existing.status = "queued"
                existing.file_path = item.get("filePath") or existing.file_path
            db.session.flush()
            created.append(
                {
                    "id": existing.id,
                    "draftId": existing.draft_id,
                    "sceneId": existing.scene_id,
                    "assetType": existing.asset_type,
                    "status": existing.status,
                    "prompt": existing.prompt,
                    "filePath": _asset_public_path(existing.file_path or ""),
                    "meta": existing.meta,
                }
            )
            continue
        asset = StoryAsset(
            draft_id=draft_id,
            scene_id=item.get("sceneId"),
            asset_type=asset_type,
            prompt=item.get("prompt"),
            file_path=item.get("filePath"),
            status="queued",
            meta=item.get("meta", {}),
        )
        db.session.add(asset)
        db.session.flush()
        created.append(
            {
                "id": asset.id,
                "draftId": asset.draft_id,
                "sceneId": asset.scene_id,
                "assetType": asset.asset_type,
                "status": asset.status,
                "prompt": asset.prompt,
                "filePath": _asset_public_path(asset.file_path or ""),
                "meta": asset.meta,
            }
        )
    db.session.commit()
    return jsonify({"message": "素材任务已创建", "assets": created})


@api_bp.get("/stories/<int:story_id>/assets")
def list_story_assets(story_id):
    _teacher_draft_or_404(story_id)
    rows = StoryAsset.query.filter_by(draft_id=story_id).order_by(StoryAsset.updated_at.desc()).all()
    return jsonify(
        [
            {
                "id": row.id,
                "draftId": row.draft_id,
                "sceneId": row.scene_id,
                "assetType": row.asset_type,
                "prompt": row.prompt,
                "filePath": _asset_public_path(row.file_path or ""),
                "status": row.status,
                "meta": row.meta,
            }
            for row in rows
        ]
    )


@api_bp.post("/assets/<int:asset_id>/execute")
def execute_asset(asset_id):
    asset = _teacher_asset_or_404(asset_id)
    payload = request.get_json(silent=True) or {}
    result = _director().generate_image(
        {
            "prompt": payload.get("prompt", asset.prompt),
            "size": payload.get("size", "1024x1024"),
            "n": payload.get("n", 1),
            "extra": payload.get("extra"),
        }
    )
    file_path = _extract_image_path(result)
    asset.prompt = payload.get("prompt", asset.prompt)
    asset.file_path = file_path or asset.file_path
    asset.status = "generated" if file_path else result.get("status", "error")
    asset.meta = {**(asset.meta or {}), "generation": _compact_generation_result(result)}
    db.session.commit()
    return jsonify(
        {
            "message": "素材生成已完成",
            "asset": _serialize_asset(asset),
        }
    )


@api_bp.post("/assets/<int:asset_id>/regenerate")
def regenerate_asset(asset_id):
    asset = _teacher_asset_or_404(asset_id)
    payload = request.get_json(force=True)
    asset.prompt = payload.get("prompt", asset.prompt)
    asset.status = "queued"
    db.session.commit()
    return jsonify({"message": "素材已重新排队生成", "asset": {"id": asset.id, "status": asset.status, "prompt": asset.prompt}})


@api_bp.post("/assets/upload")
def upload_asset():
    teacher = _teacher()
    if request.files:
        file = request.files.get("file")
        if not file:
            return jsonify({"message": "未上传文件"}), 400
        draft_id = request.form.get("draftId", type=int)
        if draft_id is not None:
            StoryDraft.query.filter_by(id=draft_id, teacher_id=teacher.id).first_or_404()
        published_story_id = request.form.get("publishedStoryId", type=int)
        if published_story_id is not None:
            _teacher_published_story_or_404(published_story_id)
        storage_root = Path(current_app.config["STORAGE_ROOT"]) / "uploads"
        storage_root.mkdir(parents=True, exist_ok=True)
        suffix = Path(file.filename or "").suffix or ".png"
        filename = secure_filename(Path(file.filename or "asset").stem) or "asset"
        target = storage_root / f"{filename}-{uuid.uuid4().hex[:8]}{suffix}"
        file.save(target)
        asset = StoryAsset(
            draft_id=draft_id,
            published_story_id=published_story_id,
            scene_id=request.form.get("sceneId"),
            asset_type=request.form.get("assetType", "scene"),
            file_path=str(target),
            prompt=request.form.get("prompt"),
            status="uploaded",
            meta={"replaceMode": "manual_upload"},
        )
        db.session.add(asset)
        db.session.commit()
        return jsonify({"message": "素材上传成功", "assetId": asset.id, "filePath": _asset_public_path(asset.file_path or "")})

    payload = request.get_json(force=True)
    draft_id = payload.get("draftId")
    if draft_id is not None:
        StoryDraft.query.filter_by(id=draft_id, teacher_id=teacher.id).first_or_404()
    published_story_id = payload.get("publishedStoryId")
    if published_story_id is not None:
        _teacher_published_story_or_404(published_story_id)
    asset = StoryAsset(
        draft_id=draft_id,
        published_story_id=published_story_id,
        scene_id=payload.get("sceneId"),
        asset_type=payload.get("assetType", "scene"),
        file_path=payload.get("filePath"),
        prompt=payload.get("prompt"),
        status="uploaded",
        meta=payload.get("meta", {}),
    )
    db.session.add(asset)
    db.session.commit()
    return jsonify({"message": "素材路径已登记", "assetId": asset.id})


@api_bp.get("/assets/<int:asset_id>")
def get_asset(asset_id):
    asset = _teacher_asset_or_404(asset_id)
    return jsonify(
        {
            "id": asset.id,
            "draftId": asset.draft_id,
            "publishedStoryId": asset.published_story_id,
            "sceneId": asset.scene_id,
            "assetType": asset.asset_type,
            "prompt": asset.prompt,
            "filePath": _asset_public_path(asset.file_path or ""),
            "status": asset.status,
            "meta": asset.meta,
        }
    )


@api_bp.get("/assets/file/<path:relative_path>")
def get_asset_file(relative_path):
    storage_root = Path(current_app.config["STORAGE_ROOT"]).resolve()
    target = (storage_root / relative_path).resolve()
    try:
        target.relative_to(storage_root)
    except ValueError:
        abort(404)
    if not target.exists() or not target.is_file():
        abort(404)
    return send_from_directory(target.parent, target.name)


@api_bp.get("/agent/status")
def agent_status():
    llm_service = DashScopeLLMService(current_app.config)
    image_service = LinApiImageService(current_app.config)
    web_search_service = TavilyWebSearchService(current_app.config)
    director = _director()
    return jsonify(
        {
            "llm": {
                "provider": "dashscope",
                "model": llm_service.model,
                "enabled": llm_service.enabled,
                "baseUrl": llm_service.base_url,
            },
            "image": {
                "provider": image_service.provider_name,
                "model": image_service.model,
                "enabled": image_service.enabled,
                "baseUrl": image_service.base_url,
            },
            "webSearch": {
                "provider": "tavily",
                "enabled": web_search_service.enabled,
                "baseUrl": web_search_service.base_url,
            },
            "agentRuntime": {
                "engine": "openai-agents-python",
                "enabled": director.runtime.available,
                "pythonVersion": platform.python_version(),
                "importError": str(director.runtime.import_error) if director.runtime.import_error else "",
            },
        }
    )


@api_bp.post("/agent/chat")
def agent_chat():
    teacher = _teacher()
    payload = request.get_json(force=True)
    try:
        result = _director().chat({**payload, "teacherId": teacher.id})
    except RuntimeError as exc:
        return _agent_error_response(exc)
    if result.get("mode") != "generate_story":
        return jsonify(result)

    story_payload = result["result"]
    draft = StoryDraft(
        title=story_payload["title"],
        theme=story_payload["theme"],
        subject=story_payload["subject"],
        status="draft",
        teacher_id=teacher.id,
        textbook_version=story_payload.get("textbookVersion"),
        chapter=story_payload.get("chapter"),
        section=story_payload.get("section"),
        knowledge_points=story_payload.get("knowledgePoints"),
        selected_dimensions=story_payload.get("selectedDimensions"),
        roles=story_payload.get("roles"),
        source_template=story_payload.get("sourceTemplate"),
        story_json=story_payload,
    )
    db.session.add(draft)
    db.session.flush()
    session = _bind_session_to_draft(payload.get("sessionId"), draft)
    db.session.commit()
    return jsonify({"draftId": draft.id, "sessionId": session.id, **result})


@api_bp.post("/agent/chat/stream")
def agent_chat_stream():
    payload = request.get_json(force=True)
    app = current_app._get_current_object()
    teacher_id = _teacher().id
    events: "queue.Queue[tuple[str, dict] | None]" = queue.Queue()

    def emit(event_name: str, data: dict):
        events.put((event_name, data))

    def worker():
        with app.app_context():
            try:
                result = _director().chat_stream({**payload, "teacherId": teacher_id}, lambda item: emit(item["type"], item))
                if result.get("mode") == "generate_story":
                    story_payload = result["result"]
                    draft = StoryDraft(
                        title=story_payload["title"],
                        theme=story_payload["theme"],
                        subject=story_payload["subject"],
                        status="draft",
                        teacher_id=teacher_id,
                        textbook_version=story_payload.get("textbookVersion"),
                        chapter=story_payload.get("chapter"),
                        section=story_payload.get("section"),
                        knowledge_points=story_payload.get("knowledgePoints"),
                        selected_dimensions=story_payload.get("selectedDimensions"),
                        roles=story_payload.get("roles"),
                        source_template=story_payload.get("sourceTemplate"),
                        story_json=story_payload,
                    )
                    db.session.add(draft)
                    db.session.flush()
                    session = _bind_session_to_draft(payload.get("sessionId"), draft)
                    db.session.commit()
                    emit("final", {"draftId": draft.id, "sessionId": session.id, **result})
                else:
                    emit("final", result)
            except Exception as exc:
                emit("error", {"message": str(exc), "errorType": exc.__class__.__name__})
            finally:
                events.put(None)

    threading.Thread(target=worker, daemon=True).start()

    @stream_with_context
    def generate():
        yield ": stream-start\n\n"
        while True:
            item = events.get()
            if item is None:
                yield "event: done\ndata: {}\n\n"
                break
            event_name, data = item
            yield _sse_event(event_name, data)

    return Response(
        generate(),
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


@api_bp.post("/agent/qa")
def agent_qa():
    payload = request.get_json(force=True)
    return jsonify(_director().chat({**payload, "mode": "qa", "teacherId": _teacher().id}))


@api_bp.post("/agent/stories/generate")
def agent_generate_story():
    teacher = _teacher()
    payload = request.get_json(force=True)
    try:
        result = _director().chat({**payload, "mode": "generate_story", "teacherId": teacher.id})
    except RuntimeError as exc:
        return _agent_error_response(exc)
    story_payload = result["result"]
    draft = StoryDraft(
        title=story_payload["title"],
        theme=story_payload["theme"],
        subject=story_payload["subject"],
        status="draft",
        teacher_id=teacher.id,
        textbook_version=story_payload.get("textbookVersion"),
        chapter=story_payload.get("chapter"),
        section=story_payload.get("section"),
        knowledge_points=story_payload.get("knowledgePoints"),
        selected_dimensions=story_payload.get("selectedDimensions"),
        roles=story_payload.get("roles"),
        source_template=story_payload.get("sourceTemplate"),
        story_json=story_payload,
    )
    db.session.add(draft)
    db.session.flush()
    session = _bind_session_to_draft(payload.get("sessionId"), draft)
    db.session.commit()
    return jsonify({"draftId": draft.id, "sessionId": session.id, **result})


@api_bp.post("/agent/stories/<int:story_id>/regenerate-scene")
def agent_regenerate_story_scene(story_id):
    draft = _teacher_draft_or_404(story_id)
    payload = request.get_json(force=True)
    current_story = _unwrap_story_payload(payload.get("story")) if isinstance(payload.get("story"), dict) else draft.story_json
    try:
        result = _director().regenerate_scene(current_story, payload["sceneId"], {**payload, "teacherId": draft.teacher_id})
    except RuntimeError as exc:
        return _agent_error_response(exc)
    story_payload = result["result"]
    draft.story_json = story_payload
    _sync_sessions_for_draft(draft)
    db.session.commit()
    return jsonify({"draftId": draft.id, "story": story_payload, "agent": result})


@api_bp.post("/agent/stories/<int:story_id>/asset-plan")
def agent_asset_plan(story_id):
    draft = _teacher_draft_or_404(story_id)
    payload = request.get_json(silent=True) or {}
    plan = _director().plan_assets(draft.id, draft.story_json, {**draft.story_json, **payload})
    return jsonify(plan)


@api_bp.post("/agent/images/generate")
def agent_generate_image():
    payload = request.get_json(force=True)
    return jsonify(_director().generate_image(payload))


def _extract_image_path(result: dict) -> str:
    images = result.get("images") or []
    if not images:
        return ""
    first = images[0]
    if isinstance(first, dict):
        if first.get("url"):
            return _localize_remote_asset(first["url"]) or first["url"]
        if first.get("b64_json"):
            storage_root = Path(current_app.config["STORAGE_ROOT"]) / "generated"
            storage_root.mkdir(parents=True, exist_ok=True)
            target = storage_root / f"linapi-{uuid.uuid4().hex[:10]}.png"
            target.write_bytes(base64.b64decode(first["b64_json"]))
            return str(target)
    if isinstance(first, str):
        return first
    return ""
