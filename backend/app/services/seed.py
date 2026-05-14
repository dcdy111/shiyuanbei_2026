import json
import os
import secrets

from ..extensions import db
from ..models import Classroom, ConversationSession, StoryDraft, Teacher, TeacherPreference


def _load_demo_teachers():
    if os.getenv("ENABLE_DEMO_SEED", "0") != "1":
        return []

    raw_payload = (os.getenv("DEMO_TEACHERS_JSON") or "").strip()
    if raw_payload:
        try:
            payload = json.loads(raw_payload)
        except json.JSONDecodeError:
            return []
        return [item for item in payload if isinstance(item, dict)]

    teachers = []
    teacher_account = (os.getenv("DEMO_TEACHER_ACCOUNT") or "").strip()
    teacher_password = os.getenv("DEMO_TEACHER_PASSWORD") or ""
    if teacher_account and teacher_password:
        teachers.append(
            {
                "name": (os.getenv("DEMO_TEACHER_NAME") or "教师示例").strip() or "教师示例",
                "account": teacher_account,
                "password": teacher_password,
                "title": (os.getenv("DEMO_TEACHER_TITLE") or "高二物理备课组长").strip(),
                "seed_classrooms": True,
            }
        )

    return teachers


def _generate_class_code():
    return f"SY{secrets.token_hex(3).upper()}"


def _prune_unexpected_teachers(allowed_accounts):
    normalized_accounts = {account.strip() for account in allowed_accounts if account and account.strip()}
    if not normalized_accounts:
        return

    extra_teachers = Teacher.query.filter(~Teacher.account.in_(normalized_accounts)).all()
    for teacher in extra_teachers:
        has_classes = Classroom.query.filter_by(teacher_id=teacher.id).count() > 0
        has_drafts = StoryDraft.query.filter_by(teacher_id=teacher.id).count() > 0
        if has_classes or has_drafts:
            continue

        for session in ConversationSession.query.filter_by(teacher_id=teacher.id).all():
            db.session.delete(session)
        preference = TeacherPreference.query.filter_by(teacher_id=teacher.id).first()
        if preference:
            db.session.delete(preference)
        db.session.delete(teacher)


def seed_initial_data():
    demo_teachers = _load_demo_teachers()
    if not demo_teachers:
        return

    seeded_teacher = None
    for item in demo_teachers:
        account = (item.get("account") or "").strip()
        password = item.get("password") or ""
        if not account or not password:
            continue
        teacher = Teacher.query.filter_by(account=account).first()
        if not teacher:
            teacher = Teacher(
                name=(item.get("name") or "教师示例").strip(),
                account=account,
                password=password,
                title=(item.get("title") or "").strip() or None,
            )
            db.session.add(teacher)
            db.session.flush()
        if item.get("seed_classrooms") and seeded_teacher is None:
            seeded_teacher = teacher

    _prune_unexpected_teachers([item.get("account") for item in demo_teachers])

    if seeded_teacher and Classroom.query.filter_by(teacher_id=seeded_teacher.id).count() == 0:
        db.session.add_all(
            [
                Classroom(name="高二（3）班", class_code=_generate_class_code(), status="active", teacher_id=seeded_teacher.id, meta={"grade": "高二"}),
                Classroom(name="高二（5）班", class_code=_generate_class_code(), status="active", teacher_id=seeded_teacher.id, meta={"grade": "高二"}),
            ]
        )
    db.session.commit()
