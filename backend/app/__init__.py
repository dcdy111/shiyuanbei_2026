from pathlib import Path

from flask import Flask, request
from sqlalchemy import inspect, text
from werkzeug.exceptions import HTTPException

from .api.routes import api_bp
from .config import Config
from .extensions import cors, db
from .models import StoryPublished, StoryPublishBinding
from .services.seed import seed_initial_data


def ensure_schema_compatibility():
    inspector = inspect(db.engine)
    story_draft_columns = {column["name"] for column in inspector.get_columns("story_drafts")} if inspector.has_table("story_drafts") else set()
    if "pinned" not in story_draft_columns:
        db.session.execute(text("ALTER TABLE story_drafts ADD COLUMN pinned BOOLEAN NOT NULL DEFAULT 0"))
        db.session.commit()
    session_columns = {column["name"] for column in inspector.get_columns("conversation_sessions")} if inspector.has_table("conversation_sessions") else set()
    if session_columns and "composer_mode" not in session_columns:
        db.session.execute(text("ALTER TABLE conversation_sessions ADD COLUMN composer_mode VARCHAR(32) NOT NULL DEFAULT 'qa'"))
        db.session.commit()
    student_columns = {column["name"] for column in inspector.get_columns("students")} if inspector.has_table("students") else set()
    if student_columns and "gender" not in student_columns:
        db.session.execute(text("ALTER TABLE students ADD COLUMN gender VARCHAR(16) NULL"))
        db.session.commit()
    if student_columns and "age" not in student_columns:
        db.session.execute(text("ALTER TABLE students ADD COLUMN age INTEGER NULL"))
        db.session.commit()
    if student_columns and "status" not in student_columns:
        db.session.execute(text("ALTER TABLE students ADD COLUMN status VARCHAR(32) NOT NULL DEFAULT 'pending'"))
        db.session.commit()
    if student_columns and "join_source" not in student_columns:
        db.session.execute(text("ALTER TABLE students ADD COLUMN join_source VARCHAR(32) NOT NULL DEFAULT 'self_registered'"))
        db.session.commit()


def normalize_active_publish_bindings():
    bindings = (
        db.session.query(StoryPublishBinding, StoryPublished)
        .join(StoryPublished, StoryPublished.id == StoryPublishBinding.published_story_id)
        .filter(StoryPublishBinding.status == "active")
        .order_by(StoryPublishBinding.classroom_id.asc(), StoryPublished.draft_id.asc(), StoryPublishBinding.id.desc())
        .all()
    )
    latest_binding_by_key = {}
    changed = False
    for binding, published in bindings:
        key = (binding.classroom_id, published.draft_id)
        if key not in latest_binding_by_key:
            latest_binding_by_key[key] = binding.id
            continue
        binding.status = "archived"
        changed = True
    if changed:
        db.session.commit()


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    Path(app.config["STORAGE_ROOT"]).mkdir(parents=True, exist_ok=True)

    db.init_app(app)
    cors.init_app(app, resources={r"/api/*": {"origins": "*"}})

    app.register_blueprint(api_bp, url_prefix="/api")

    with app.app_context():
        db.create_all()
        ensure_schema_compatibility()
        seed_initial_data()
        normalize_active_publish_bindings()

    @app.get("/health")
    def health():
        return {
            "status": "ok",
            "service": "shiyuan-workshop-backend",
            "testing": bool(app.config.get("TESTING")),
        }

    @app.errorhandler(HTTPException)
    def handle_http_exception(exc: HTTPException):
        if request.path.startswith("/api/"):
            return {"message": exc.description or exc.name, "statusCode": exc.code}, exc.code
        return exc

    return app
