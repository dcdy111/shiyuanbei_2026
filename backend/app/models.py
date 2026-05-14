from datetime import datetime

from .extensions import db


class TimestampMixin:
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)


class Teacher(TimestampMixin, db.Model):
    __tablename__ = "teachers"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(64), nullable=False)
    account = db.Column(db.String(64), unique=True, nullable=False)
    password = db.Column(db.String(128), nullable=False)
    title = db.Column(db.String(128), nullable=True)


class TeacherPreference(TimestampMixin, db.Model):
    __tablename__ = "teacher_preferences"

    id = db.Column(db.Integer, primary_key=True)
    teacher_id = db.Column(db.Integer, db.ForeignKey("teachers.id"), nullable=False, unique=True)
    profile = db.Column(db.JSON, nullable=False, default=dict)


class Classroom(TimestampMixin, db.Model):
    __tablename__ = "classrooms"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(128), nullable=False)
    class_code = db.Column(db.String(32), unique=True, nullable=False, index=True)
    status = db.Column(db.String(32), default="active", nullable=False)
    teacher_id = db.Column(db.Integer, db.ForeignKey("teachers.id"), nullable=False)
    meta = db.Column(db.JSON, nullable=True)


class Student(TimestampMixin, db.Model):
    __tablename__ = "students"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(64), nullable=False)
    student_no = db.Column(db.String(64), nullable=True)
    gender = db.Column(db.String(16), nullable=True)
    age = db.Column(db.Integer, nullable=True)
    status = db.Column(db.String(32), nullable=False, default="pending")
    join_source = db.Column(db.String(32), nullable=False, default="self_registered")
    classroom_id = db.Column(db.Integer, db.ForeignKey("classrooms.id"), nullable=False)


class StoryDraft(TimestampMixin, db.Model):
    __tablename__ = "story_drafts"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(255), nullable=False)
    theme = db.Column(db.String(128), nullable=False)
    subject = db.Column(db.String(64), nullable=False)
    status = db.Column(db.String(32), nullable=False, default="draft")
    teacher_id = db.Column(db.Integer, db.ForeignKey("teachers.id"), nullable=False)
    textbook_version = db.Column(db.String(64), nullable=True)
    chapter = db.Column(db.String(255), nullable=True)
    section = db.Column(db.String(255), nullable=True)
    knowledge_points = db.Column(db.JSON, nullable=True)
    selected_dimensions = db.Column(db.JSON, nullable=True)
    roles = db.Column(db.JSON, nullable=True)
    source_template = db.Column(db.String(255), nullable=True)
    pinned = db.Column(db.Boolean, nullable=False, default=False)
    story_json = db.Column(db.JSON, nullable=False)


class ConversationSession(TimestampMixin, db.Model):
    __tablename__ = "conversation_sessions"

    id = db.Column(db.Integer, primary_key=True)
    teacher_id = db.Column(db.Integer, db.ForeignKey("teachers.id"), nullable=False)
    session_type = db.Column(db.String(32), nullable=False, default="qa")
    composer_mode = db.Column(db.String(32), nullable=False, default="qa")
    title = db.Column(db.String(255), nullable=False)
    subtitle = db.Column(db.String(255), nullable=True)
    pinned = db.Column(db.Boolean, nullable=False, default=False)
    draft_id = db.Column(db.Integer, db.ForeignKey("story_drafts.id"), nullable=True)
    messages_json = db.Column(db.JSON, nullable=False, default=list)


class StoryPublished(TimestampMixin, db.Model):
    __tablename__ = "story_published"

    id = db.Column(db.Integer, primary_key=True)
    draft_id = db.Column(db.Integer, db.ForeignKey("story_drafts.id"), nullable=False)
    title = db.Column(db.String(255), nullable=False)
    status = db.Column(db.String(32), nullable=False, default="published")
    story_json = db.Column(db.JSON, nullable=False)
    published_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)


class StoryPublishBinding(TimestampMixin, db.Model):
    __tablename__ = "story_publish_bindings"

    id = db.Column(db.Integer, primary_key=True)
    published_story_id = db.Column(db.Integer, db.ForeignKey("story_published.id"), nullable=False)
    classroom_id = db.Column(db.Integer, db.ForeignKey("classrooms.id"), nullable=False)
    status = db.Column(db.String(32), nullable=False, default="active")


class StudentAttempt(TimestampMixin, db.Model):
    __tablename__ = "student_attempts"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("students.id"), nullable=False)
    story_published_id = db.Column(db.Integer, db.ForeignKey("story_published.id"), nullable=False)
    classroom_id = db.Column(db.Integer, db.ForeignKey("classrooms.id"), nullable=False)
    team = db.Column(db.String(128), nullable=False)
    science_correct = db.Column(db.Integer, nullable=False, default=0)
    science_total = db.Column(db.Integer, nullable=False, default=0)
    spirit_scores = db.Column(db.JSON, nullable=False)
    title = db.Column(db.String(128), nullable=True)
    result_summary = db.Column(db.Text, nullable=True)
    status = db.Column(db.String(32), nullable=False, default="completed")
    started_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    completed_at = db.Column(db.DateTime, nullable=True)


class StudentAttemptAnswer(TimestampMixin, db.Model):
    __tablename__ = "student_attempt_answers"

    id = db.Column(db.Integer, primary_key=True)
    attempt_id = db.Column(db.Integer, db.ForeignKey("student_attempts.id"), nullable=False)
    scene_id = db.Column(db.String(128), nullable=False)
    scene_title = db.Column(db.String(255), nullable=False)
    option_id = db.Column(db.String(32), nullable=False)
    option_label = db.Column(db.Text, nullable=False)
    correct = db.Column(db.Boolean, nullable=True)
    result_text = db.Column(db.Text, nullable=True)
    spirit_delta = db.Column(db.JSON, nullable=True)
    answer_order = db.Column(db.Integer, nullable=False, default=0)


class StoryAsset(TimestampMixin, db.Model):
    __tablename__ = "story_assets"

    id = db.Column(db.Integer, primary_key=True)
    draft_id = db.Column(db.Integer, db.ForeignKey("story_drafts.id"), nullable=True)
    published_story_id = db.Column(db.Integer, db.ForeignKey("story_published.id"), nullable=True)
    scene_id = db.Column(db.String(128), nullable=True)
    asset_type = db.Column(db.String(64), nullable=False)
    prompt = db.Column(db.Text, nullable=True)
    file_path = db.Column(db.String(512), nullable=True)
    status = db.Column(db.String(32), nullable=False, default="pending")
    meta = db.Column(db.JSON, nullable=True)


class ArchiveEntry(TimestampMixin, db.Model):
    __tablename__ = "archive_entries"

    id = db.Column(db.Integer, primary_key=True)
    category = db.Column(db.String(64), nullable=False)
    title = db.Column(db.String(255), nullable=False)
    slug = db.Column(db.String(255), unique=True, nullable=False)
    content = db.Column(db.JSON, nullable=False)
    source_path = db.Column(db.String(512), nullable=True)


class AgentJob(TimestampMixin, db.Model):
    __tablename__ = "agent_jobs"

    id = db.Column(db.Integer, primary_key=True)
    job_type = db.Column(db.String(64), nullable=False)
    status = db.Column(db.String(32), nullable=False, default="pending")
    payload = db.Column(db.JSON, nullable=True)
    result = db.Column(db.JSON, nullable=True)


class KBCache(TimestampMixin, db.Model):
    __tablename__ = "kb_cache"

    id = db.Column(db.Integer, primary_key=True)
    cache_key = db.Column(db.String(255), unique=True, nullable=False, index=True)
    query_type = db.Column(db.String(64), nullable=False)
    query_payload = db.Column(db.JSON, nullable=False)
    response_payload = db.Column(db.JSON, nullable=False)
    source_paths = db.Column(db.JSON, nullable=True)
