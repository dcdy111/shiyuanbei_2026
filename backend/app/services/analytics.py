from collections import Counter
from datetime import datetime, timedelta

from ..models import Classroom, ConversationSession, Student, StudentAttempt, StudentAttemptAnswer, StoryDraft, StoryPublished, StoryPublishBinding
from .title_catalog import normalize_title_catalog, resolve_title_result_with_override, title_slots


SPIRIT_KEYS = ["爱国", "创新", "求实", "奉献", "协同", "育人"]


def _build_draft_version_index(published_rows):
    version_index = {}
    grouped = {}
    for row in sorted(published_rows, key=lambda item: ((item.published_at or item.created_at), item.id)):
        grouped.setdefault(row.draft_id, []).append(row)
    for draft_id, rows in grouped.items():
        for index, row in enumerate(rows, start=1):
            version_index[row.id] = index
    return version_index


def build_story_analytics(story_id):
    attempts = StudentAttempt.query.filter_by(story_published_id=story_id).order_by(StudentAttempt.id.desc()).all()
    answers = (
        StudentAttemptAnswer.query.join(StudentAttempt, StudentAttempt.id == StudentAttemptAnswer.attempt_id)
        .filter(StudentAttempt.story_published_id == story_id)
        .all()
    )
    option_counter = Counter((item.scene_title, item.option_label) for item in answers)
    failure_counter = Counter(item.scene_title for item in answers if item.correct is False)
    spirit_avg = _average_spirits(attempts)
    return {
        "attemptCount": len(attempts),
        "averageScienceCorrectRate": _average_correct_rate(attempts),
        "spiritAverage": spirit_avg,
        "topOptions": [{"sceneTitle": key[0], "optionLabel": key[1], "count": count} for key, count in option_counter.most_common(10)],
        "failureNodes": [{"sceneTitle": key, "count": count} for key, count in failure_counter.most_common(10)],
        "recentAttempts": [_serialize_attempt(item, include_student=True, include_last_option=True) for item in attempts[:12]],
    }


def build_draft_story_analytics(draft_id, classroom_id=None, range_key="7d", granularity="day"):
    draft = StoryDraft.query.get(draft_id)
    published_rows = StoryPublished.query.filter_by(draft_id=draft_id).order_by(StoryPublished.id.desc()).all()
    version_index = _build_draft_version_index(published_rows)
    if classroom_id is not None:
        allowed_ids = {
            row.published_story_id
            for row in StoryPublishBinding.query.filter_by(classroom_id=classroom_id, status="active").all()
        }
        published_rows = [row for row in published_rows if row.id in allowed_ids]

    published_ids = [row.id for row in published_rows]
    binding_rows = StoryPublishBinding.query.filter(StoryPublishBinding.published_story_id.in_(published_ids)).all() if published_ids else []
    sessions = ConversationSession.query.filter_by(draft_id=draft_id).all()
    if not published_ids:
        return {
            "attemptCount": 0,
            "averageScienceCorrectRate": 0,
            "spiritAverage": {key: 0 for key in SPIRIT_KEYS},
            "topOptions": [],
            "failureNodes": [],
            "recentAttempts": [],
            "timeline": [],
            "managementSummary": _build_story_management_summary(draft, sessions, published_rows, binding_rows),
            "publishTargets": [],
            "recentActivities": _build_story_recent_activities(draft, sessions, published_rows, binding_rows),
            "currentVersionNumber": version_index.get(published_rows[0].id, 0) if published_rows else 0,
        }

    attempt_query = StudentAttempt.query.filter(StudentAttempt.story_published_id.in_(published_ids))
    if classroom_id is not None:
        attempt_query = attempt_query.filter(StudentAttempt.classroom_id == classroom_id)
    attempts = attempt_query.order_by(StudentAttempt.id.desc()).all()

    answers_query = StudentAttemptAnswer.query.join(StudentAttempt, StudentAttempt.id == StudentAttemptAnswer.attempt_id).filter(
        StudentAttempt.story_published_id.in_(published_ids)
    )
    if classroom_id is not None:
        answers_query = answers_query.filter(StudentAttempt.classroom_id == classroom_id)
    answers = answers_query.all()
    scene_diagnostics = _build_scene_diagnostics(attempts, answers, published_rows, draft)

    option_counter = Counter((item.scene_title, item.option_label) for item in answers)
    failure_counter = Counter(item.scene_title for item in answers if item.correct is False)
    return {
        "attemptCount": len(attempts),
        "averageScienceCorrectRate": _average_correct_rate(attempts),
        "spiritAverage": _average_spirits(attempts),
        "topOptions": [{"sceneTitle": key[0], "optionLabel": key[1], "count": count} for key, count in option_counter.most_common(10)],
        "failureNodes": [{"sceneTitle": key, "count": count} for key, count in failure_counter.most_common(10)],
        "recentAttempts": [_serialize_attempt(item, include_student=True, include_last_option=True) for item in attempts[:12]],
        "timeline": _build_attempt_timeline(attempts, range_key, granularity),
        "managementSummary": _build_story_management_summary(draft, sessions, published_rows, binding_rows),
        "publishTargets": _build_story_publish_targets(binding_rows),
        "recentActivities": _build_story_recent_activities(draft, sessions, published_rows, binding_rows),
        "currentVersionNumber": version_index.get(published_rows[0].id, 0) if published_rows else 0,
        "sceneDiagnostics": scene_diagnostics["scenes"],
        "phaseHeatmap": scene_diagnostics["phases"],
        "errorTimeBuckets": scene_diagnostics["errorTimeBuckets"],
        "topWrongOptions": scene_diagnostics["topWrongOptions"],
        "spiritDrift": scene_diagnostics["spiritDrift"],
        "diagnosticSummary": scene_diagnostics["summary"],
    }


def build_classroom_analytics(classroom_id, range_key="7d", granularity="day"):
    classroom = Classroom.query.get(classroom_id)
    attempts = StudentAttempt.query.filter_by(classroom_id=classroom_id).all()
    students = Student.query.filter_by(classroom_id=classroom_id).all()
    bindings = StoryPublishBinding.query.filter_by(classroom_id=classroom_id, status="active").all()
    stories = build_classroom_story_options(classroom_id)
    answers = (
        StudentAttemptAnswer.query.join(StudentAttempt, StudentAttempt.id == StudentAttemptAnswer.attempt_id)
        .filter(StudentAttempt.classroom_id == classroom_id)
        .all()
    )
    team_counter = Counter(item.team for item in attempts)
    option_counter = Counter((item.scene_title, item.option_label) for item in answers)
    failure_counter = Counter(item.scene_title for item in answers if item.correct is False)
    students_with_attempt = {item.student_id for item in attempts}
    return {
        "studentCount": len(students),
        "attemptCount": len(attempts),
        "averageScienceCorrectRate": _average_correct_rate(attempts),
        "spiritAverage": _average_spirits(attempts),
        "teamDistribution": [{"team": team, "count": count} for team, count in team_counter.items()],
        "completionRate": round((len(students_with_attempt) / len(students)) * 100, 2) if students else 0,
        "topOptions": [{"sceneTitle": key[0], "optionLabel": key[1], "count": count} for key, count in option_counter.most_common(8)],
        "failureNodes": [{"sceneTitle": key, "count": count} for key, count in failure_counter.most_common(8)],
        "recentAttempts": [_serialize_attempt(item, include_student=True, include_story=True) for item in sorted(attempts, key=lambda row: row.id, reverse=True)[:12]],
        "studentAccuracy": _build_student_accuracy(students, attempts),
        "timeline": _build_attempt_timeline(attempts, range_key, granularity),
        "managementSummary": _build_classroom_management_summary(classroom, students, bindings, stories),
        "rosterStatus": _build_classroom_roster_status(students),
        "storyLinks": stories,
        "recentActivities": _build_classroom_recent_activities(classroom, students, bindings),
    }


def build_student_analytics(student_id):
    attempts = StudentAttempt.query.filter_by(student_id=student_id).order_by(StudentAttempt.id.desc()).all()
    stories = {row.id: row for row in StoryPublished.query.filter(StoryPublished.id.in_([item.story_published_id for item in attempts])).all()} if attempts else {}
    story_groups = {}
    for attempt in reversed(attempts):
        story = stories.get(attempt.story_published_id)
        story_catalog = normalize_title_catalog((story.story_json or {}).get("titleCatalog")) if story else None
        title_meta = resolve_title_result_with_override(attempt.science_correct, attempt.science_total, attempt.spirit_scores or {}, attempt.title, catalog=story_catalog)
        group = story_groups.setdefault(
            attempt.story_published_id,
            {
                "storyId": attempt.story_published_id,
                "storyTitle": story.title if story else f"剧情 {attempt.story_published_id}",
                "storySubtitle": (story.story_json or {}).get("subtitle") if story else "",
                "titles": {
                    item["key"]: {
                        **item,
                        "earned": False,
                        "unlockedAt": None,
                        "attemptId": None,
                    }
                    for item in (story_catalog or title_slots())
                },
                "history": [],
            },
        )
        slot = group["titles"].get(title_meta["key"])
        if slot and not slot["earned"]:
            slot["earned"] = True
            slot["unlockedAt"] = attempt.completed_at.isoformat() if attempt.completed_at else None
            slot["attemptId"] = attempt.id
        group["history"].append(_serialize_attempt(attempt, include_last_option=True, include_story=True))

    story_library = []
    total_earned = 0
    for group in story_groups.values():
        titles = list(group["titles"].values())
        earned_count = sum(1 for item in titles if item["earned"])
        total_earned += earned_count
        latest = group["history"][-1] if group["history"] else None
        story_library.append(
            {
                "storyId": group["storyId"],
                "storyTitle": group["storyTitle"],
                "storySubtitle": group["storySubtitle"],
                "earnedCount": earned_count,
                "titleCount": len(titles),
                "latest": latest,
                "titles": titles,
                "history": list(reversed(group["history"])),
            }
        )
    story_library.sort(key=lambda item: item["latest"]["completedAt"] if item["latest"] else "", reverse=True)
    return {
        "attemptCount": len(attempts),
        "latest": _serialize_attempt(attempts[0], include_student=True, include_last_option=True) if attempts else None,
        "history": [_serialize_attempt(item, include_student=True, include_last_option=True) for item in attempts],
        "gallery": {
            "storyCount": len(story_library),
            "earnedTitleCount": total_earned,
            "totalTitleCount": len(story_library) * len(title_slots()),
            "stories": story_library,
        },
    }


def build_analytics_classroom_options(teacher_id=None):
    classroom_query = Classroom.query
    if teacher_id is not None:
        classroom_query = classroom_query.filter(Classroom.teacher_id == teacher_id)
    classrooms = classroom_query.order_by(Classroom.updated_at.desc(), Classroom.id.desc()).all()
    if not classrooms:
        return []

    classroom_ids = [row.id for row in classrooms]
    binding_rows = StoryPublishBinding.query.filter(StoryPublishBinding.classroom_id.in_(classroom_ids), StoryPublishBinding.status == "active").all()
    story_count_by_classroom = Counter(row.classroom_id for row in binding_rows)
    attempt_count_by_classroom = Counter(item.classroom_id for item in StudentAttempt.query.filter(StudentAttempt.classroom_id.in_(classroom_ids)).all())
    students = Student.query.filter(Student.classroom_id.in_(classroom_ids)).all()
    student_count_by_classroom = Counter(item.classroom_id for item in students)
    pending_count_by_classroom = Counter(item.classroom_id for item in students if item.status == "pending")
    approved_count_by_classroom = Counter(item.classroom_id for item in students if item.status == "approved")

    items = []
    for classroom in classrooms:
        items.append(
            {
                "id": classroom.id,
                "name": classroom.name,
                "classCode": classroom.class_code,
                "status": classroom.status,
                "studentCount": student_count_by_classroom.get(classroom.id, 0),
                "approvedStudentCount": approved_count_by_classroom.get(classroom.id, 0),
                "pendingStudentCount": pending_count_by_classroom.get(classroom.id, 0),
                "storyCount": story_count_by_classroom.get(classroom.id, 0),
                "attemptCount": attempt_count_by_classroom.get(classroom.id, 0),
                "updatedAt": classroom.updated_at.isoformat(),
            }
        )
    return items


def build_analytics_overview(range_key="7d", granularity="day", teacher_id=None):
    classroom_options = build_analytics_classroom_options(teacher_id=teacher_id)
    classroom_ids = [item["id"] for item in classroom_options]
    students = Student.query.filter(Student.classroom_id.in_(classroom_ids)).all() if classroom_ids else []
    attempts = StudentAttempt.query.filter(StudentAttempt.classroom_id.in_(classroom_ids)).all() if classroom_ids else []
    sessions_query = ConversationSession.query
    drafts_query = StoryDraft.query
    published_query = StoryPublished.query
    binding_query = StoryPublishBinding.query
    if teacher_id is not None:
        sessions_query = sessions_query.filter(ConversationSession.teacher_id == teacher_id)
        drafts_query = drafts_query.filter(StoryDraft.teacher_id == teacher_id)
        published_query = published_query.join(StoryDraft, StoryDraft.id == StoryPublished.draft_id).filter(StoryDraft.teacher_id == teacher_id)
        binding_query = binding_query.join(Classroom, Classroom.id == StoryPublishBinding.classroom_id).filter(Classroom.teacher_id == teacher_id)
    sessions = sessions_query.order_by(ConversationSession.updated_at.desc()).all()
    drafts = drafts_query.order_by(StoryDraft.updated_at.desc()).all()
    published_rows = published_query.order_by(StoryPublished.published_at.desc()).all()
    binding_rows = binding_query.order_by(StoryPublishBinding.updated_at.desc()).all()
    students_with_attempt = {item.student_id for item in attempts}

    draft_counter = Counter()
    draft_attempts = {}
    published_by_id = {row.id: row for row in published_rows}
    for attempt in attempts:
        published = published_by_id.get(attempt.story_published_id)
        if not published:
            continue
        draft_id = published.draft_id or published.id
        draft_counter[draft_id] += 1
        draft_attempts.setdefault(draft_id, []).append(attempt)

    story_comparison = []
    for draft_id, count in draft_counter.most_common(8):
        story_attempts = draft_attempts.get(draft_id, [])
        published = next((row for row in published_rows if (row.draft_id or row.id) == draft_id), None)
        story_comparison.append(
            {
                "draftId": published.draft_id if published else None,
                "title": published.title if published else f"剧本 {draft_id}",
                "attemptCount": count,
                "averageCorrectRate": _average_correct_rate(story_attempts),
                "publishClassCount": _count_published_story_classes(published.id if published else None),
            }
        )

    published_ids = [row.id for row in published_rows]
    bindings_by_published = Counter(row.published_story_id for row in binding_rows if row.status == "active")
    published_count_by_draft = Counter(row.draft_id for row in published_rows)
    active_classroom_count = sum(1 for row in classroom_options if row["status"] == "active")
    approved_student_count = sum(1 for row in students if row.status == "approved")
    pending_student_count = sum(1 for row in students if row.status == "pending")
    story_status = Counter(row.status for row in drafts)

    return {
        "studentCount": len(students),
        "attemptCount": len(attempts),
        "averageScienceCorrectRate": _average_correct_rate(attempts),
        "completionRate": round((len(students_with_attempt) / len(students)) * 100, 2) if students else 0,
        "spiritAverage": _average_spirits(attempts),
        "timeline": _build_management_timeline(range_key, granularity, sessions, drafts, published_rows, classroom_options, students, binding_rows),
        "moduleSummary": {
            "workbench": {
                "sessionCount": len(sessions),
                "storySessionCount": sum(1 for row in sessions if row.session_type == "story"),
                "qaSessionCount": sum(1 for row in sessions if row.session_type == "qa"),
                "pinnedCount": sum(1 for row in sessions if row.pinned),
            },
            "stories": {
                "draftCount": len(drafts),
                "draftStatus": {
                    "draft": story_status.get("draft", 0),
                    "published": story_status.get("published", 0),
                    "archived": story_status.get("archived", 0),
                },
                "publishedVersionCount": len(published_rows),
                "activeBindingCount": sum(1 for row in binding_rows if row.status == "active"),
                "sceneCount": sum(len((row.story_json or {}).get("scenes") or []) for row in drafts),
            },
            "classes": {
                "classroomCount": len(classroom_options),
                "activeClassroomCount": active_classroom_count,
                "studentCount": len(students),
                "approvedStudentCount": approved_student_count,
                "pendingStudentCount": pending_student_count,
            },
        },
        "processFunnel": [
            {"label": "工坊会话", "value": sum(1 for row in sessions if row.session_type == "story")},
            {"label": "剧本草稿", "value": len(drafts)},
            {"label": "发布版本", "value": len(published_rows)},
            {"label": "班级投放", "value": sum(1 for row in binding_rows if row.status == "active")},
        ],
        "classComparison": [
            {
                "classroomId": item["id"],
                "name": item["name"],
                "attemptCount": item["attemptCount"],
                "studentCount": item["studentCount"],
                "storyCount": item["storyCount"],
                "approvedStudentCount": item["approvedStudentCount"],
                "pendingStudentCount": item["pendingStudentCount"],
                "completionRate": build_classroom_analytics(item["id"], range_key)["completionRate"],
                "averageCorrectRate": build_classroom_analytics(item["id"], range_key)["averageScienceCorrectRate"],
            }
            for item in classroom_options[:8]
        ],
        "storyComparison": [
            {
                "draftId": row.id,
                "title": row.title,
                "status": row.status,
                "sceneCount": len((row.story_json or {}).get("scenes") or []),
                "publishedCount": published_count_by_draft.get(row.id, 0),
                "publishClassCount": sum(
                    bindings_by_published.get(published.id, 0)
                    for published in published_rows
                    if published.draft_id == row.id
                ),
                "attemptCount": next((item["attemptCount"] for item in story_comparison if item["draftId"] == row.id), 0),
            }
            for row in drafts[:10]
        ],
        "recentActivities": _build_overview_recent_activities(sessions, drafts, classroom_options, students, published_rows, binding_rows),
    }


def build_classroom_story_options(classroom_id):
    bindings = StoryPublishBinding.query.filter_by(classroom_id=classroom_id, status="active").all()
    if not bindings:
        return []

    published_ids = [row.published_story_id for row in bindings]
    published_rows = StoryPublished.query.filter(StoryPublished.id.in_(published_ids)).order_by(StoryPublished.id.desc()).all()
    all_published_rows = (
        StoryPublished.query.filter(StoryPublished.draft_id.in_([row.draft_id for row in published_rows if row.draft_id]))
        .order_by(StoryPublished.id.asc())
        .all()
        if published_rows
        else []
    )
    version_index = _build_draft_version_index(all_published_rows)
    attempt_count_by_story = Counter(
        item.story_published_id for item in StudentAttempt.query.filter(StudentAttempt.story_published_id.in_(published_ids), StudentAttempt.classroom_id == classroom_id).all()
    )

    grouped = {}
    for row in published_rows:
        group_key = row.draft_id or f"published-{row.id}"
        draft = StoryDraft.query.get(row.draft_id) if row.draft_id else None
        story_json = row.story_json or {}
        current = grouped.get(group_key)
        if not current:
            current = {
                "draftId": row.draft_id,
                "publishedStoryId": row.id,
                "title": row.title,
                "textbookVersion": (draft.textbook_version if draft else None) or story_json.get("textbookVersion") or "",
                "chapter": (draft.chapter if draft else None) or story_json.get("chapter") or "",
                "attemptCount": 0,
                "publishedCount": 0,
                "sceneCount": len(story_json.get("scenes") or []) if story_json else len((draft.story_json or {}).get("scenes") or []) if draft else 0,
                "publishedIds": [],
                "updatedAt": row.published_at.isoformat() if row.published_at else row.updated_at.isoformat(),
                "versionNumber": version_index.get(row.id, 1),
            }
            grouped[group_key] = current
        current["attemptCount"] += attempt_count_by_story.get(row.id, 0)
        current["publishedCount"] += 1
        current["publishedIds"].append(row.id)

    items = list(grouped.values())
    items.sort(key=lambda item: item["updatedAt"], reverse=True)
    return items


def _resolve_range_days(range_key):
    return 30 if str(range_key).lower() == "30d" else 7


def _build_attempt_timeline(attempts, range_key, granularity="day"):
    if str(granularity).lower() == "week":
        return _build_weekly_attempt_timeline(attempts, range_key)
    days = _resolve_range_days(range_key)
    end_date = datetime.utcnow().date()
    dates = [end_date - timedelta(days=offset) for offset in range(days - 1, -1, -1)]
    bucket = {
        day.isoformat(): {
            "date": day.isoformat(),
            "label": day.strftime("%m/%d"),
            "attemptCount": 0,
            "averageCorrectRate": 0,
            "_rates": [],
        }
        for day in dates
    }

    for item in attempts:
        when = item.completed_at or item.started_at or item.created_at
        if not when:
            continue
        key = when.date().isoformat()
        if key not in bucket:
            continue
        bucket[key]["attemptCount"] += 1
        if item.science_total:
            bucket[key]["_rates"].append((item.science_correct / item.science_total) * 100)

    timeline = []
    for day in dates:
        entry = bucket[day.isoformat()]
        rates = entry.pop("_rates")
        entry["averageCorrectRate"] = round(sum(rates) / len(rates), 2) if rates else 0
        timeline.append(entry)
    return timeline


def _build_weekly_attempt_timeline(attempts, range_key):
    days = _resolve_range_days(range_key)
    end_date = datetime.utcnow().date()
    start_date = end_date - timedelta(days=days - 1)
    weeks = []
    cursor = start_date
    while cursor <= end_date:
      week_end = min(cursor + timedelta(days=6), end_date)
      weeks.append((cursor, week_end))
      cursor = week_end + timedelta(days=1)

    attempt_groups = {f"{start.isoformat()}_{end.isoformat()}": [] for start, end in weeks}
    for item in attempts:
        when = item.completed_at or item.started_at or item.created_at
        if not when:
            continue
        day = when.date()
        for start, end in weeks:
            if start <= day <= end:
                attempt_groups[f"{start.isoformat()}_{end.isoformat()}"].append(item)
                break

    timeline = []
    for start, end in weeks:
        group = attempt_groups[f"{start.isoformat()}_{end.isoformat()}"]
        timeline.append(
            {
                "date": start.isoformat(),
                "label": f"{start.strftime('%m/%d')}-{end.strftime('%m/%d')}",
                "attemptCount": len(group),
                "averageCorrectRate": _average_correct_rate(group),
            }
        )
    return timeline


def _build_management_timeline(range_key, granularity, sessions, drafts, published_rows, classrooms, students, bindings):
    if str(granularity).lower() == "week":
        return _build_weekly_management_timeline(range_key, sessions, drafts, published_rows, classrooms, students, bindings)
    days = _resolve_range_days(range_key)
    end_date = datetime.utcnow().date()
    dates = [end_date - timedelta(days=offset) for offset in range(days - 1, -1, -1)]
    bucket = {
        day.isoformat(): {
            "date": day.isoformat(),
            "label": day.strftime("%m/%d"),
            "sessionCount": 0,
            "draftCount": 0,
            "publishCount": 0,
            "classroomCount": 0,
            "studentCount": 0,
            "bindingCount": 0,
            "totalActivity": 0,
        }
        for day in dates
    }

    def add(rows, field_name, dt_getter):
        for row in rows:
            when = dt_getter(row)
            if not when:
                continue
            key = when.date().isoformat()
            if key not in bucket:
                continue
            bucket[key][field_name] += 1
            bucket[key]["totalActivity"] += 1

    add(sessions, "sessionCount", lambda row: row.updated_at or row.created_at)
    add(drafts, "draftCount", lambda row: row.updated_at or row.created_at)
    add(published_rows, "publishCount", lambda row: row.published_at or row.updated_at or row.created_at)
    add(classrooms, "classroomCount", lambda row: _parse_iso(row["updatedAt"]) if isinstance(row, dict) else row.updated_at)
    add(students, "studentCount", lambda row: row.updated_at or row.created_at)
    add(bindings, "bindingCount", lambda row: row.updated_at or row.created_at)
    return [bucket[day.isoformat()] for day in dates]


def _build_weekly_management_timeline(range_key, sessions, drafts, published_rows, classrooms, students, bindings):
    days = _resolve_range_days(range_key)
    end_date = datetime.utcnow().date()
    start_date = end_date - timedelta(days=days - 1)
    weeks = []
    cursor = start_date
    while cursor <= end_date:
        week_end = min(cursor + timedelta(days=6), end_date)
        weeks.append((cursor, week_end))
        cursor = week_end + timedelta(days=1)

    bucket = {
        f"{start.isoformat()}_{end.isoformat()}": {
            "date": start.isoformat(),
            "label": f"{start.strftime('%m/%d')}-{end.strftime('%m/%d')}",
            "sessionCount": 0,
            "draftCount": 0,
            "publishCount": 0,
            "classroomCount": 0,
            "studentCount": 0,
            "bindingCount": 0,
            "totalActivity": 0,
        }
        for start, end in weeks
    }

    def add(rows, field_name, dt_getter):
        for row in rows:
            when = dt_getter(row)
            if not when:
                continue
            day = when.date()
            for start, end in weeks:
                if start <= day <= end:
                    key = f"{start.isoformat()}_{end.isoformat()}"
                    bucket[key][field_name] += 1
                    bucket[key]["totalActivity"] += 1
                    break

    add(sessions, "sessionCount", lambda row: row.updated_at or row.created_at)
    add(drafts, "draftCount", lambda row: row.updated_at or row.created_at)
    add(published_rows, "publishCount", lambda row: row.published_at or row.updated_at or row.created_at)
    add(classrooms, "classroomCount", lambda row: _parse_iso(row["updatedAt"]) if isinstance(row, dict) else row.updated_at)
    add(students, "studentCount", lambda row: row.updated_at or row.created_at)
    add(bindings, "bindingCount", lambda row: row.updated_at or row.created_at)
    return [bucket[f"{start.isoformat()}_{end.isoformat()}"] for start, end in weeks]


def _parse_iso(value):
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _count_published_story_classes(published_story_id):
    if not published_story_id:
        return 0
    return StoryPublishBinding.query.filter_by(published_story_id=published_story_id, status="active").count()


def _build_classroom_management_summary(classroom, students, bindings, stories):
    return {
        "name": classroom.name if classroom else "",
        "status": classroom.status if classroom else "inactive",
        "studentCount": len(students),
        "approvedStudentCount": sum(1 for row in students if row.status == "approved"),
        "pendingStudentCount": sum(1 for row in students if row.status == "pending"),
        "publishedStoryCount": len(stories),
        "bindingCount": len(bindings),
    }


def _build_story_management_summary(draft, sessions, published_rows, binding_rows):
    story_payload = draft.story_json if draft else {}
    class_ids = {row.classroom_id for row in binding_rows}
    return {
        "title": draft.title if draft else "",
        "status": draft.status if draft else "draft",
        "sceneCount": len((story_payload or {}).get("scenes") or []),
        "sessionCount": len(sessions),
        "publishedCount": len(published_rows),
        "publishClassCount": len(class_ids),
        "knowledgePointCount": len(draft.knowledge_points or []) if draft else 0,
        "updatedAt": draft.updated_at.isoformat() if draft and draft.updated_at else None,
    }


def _build_scene_diagnostics(attempts, answers, published_rows, draft):
    story_payload = (published_rows[0].story_json if published_rows else None) or (draft.story_json if draft else {}) or {}
    scenes = story_payload.get("scenes") or []
    scene_meta = {}
    for index, scene in enumerate(scenes):
        scene_id = scene.get("id") or f"scene-{index + 1}"
        scene_meta[scene_id] = {
            "sceneId": scene_id,
            "title": scene.get("title") or f"场景 {index + 1}",
            "phase": scene.get("chapter") or "未分幕",
            "challengeType": ((scene.get("challenge") or {}).get("type")) or "unknown",
            "order": index + 1,
        }

    attempts_by_id = {item.id: item for item in attempts}
    scene_rows = {}
    phase_rows = {}
    wrong_option_counter = Counter()
    time_buckets = Counter()
    spirit_drift = {key: 0 for key in SPIRIT_KEYS}
    spirit_phase = {}

    for answer in answers:
        meta = scene_meta.get(answer.scene_id) or {
            "sceneId": answer.scene_id,
            "title": answer.scene_title,
            "phase": "未分幕",
            "challengeType": "unknown",
            "order": 999,
        }
        row = scene_rows.setdefault(
            meta["sceneId"],
            {
                **meta,
                "attemptIds": set(),
                "wrongCount": 0,
                "answerCount": 0,
                "wrongOptions": Counter(),
                "spiritDelta": {key: 0 for key in SPIRIT_KEYS},
            },
        )
        row["answerCount"] += 1
        if answer.attempt_id:
            row["attemptIds"].add(answer.attempt_id)
        if answer.correct is False:
            row["wrongCount"] += 1
            row["wrongOptions"][answer.option_label] += 1
            wrong_option_counter[(meta["title"], answer.option_label)] += 1
            attempt = attempts_by_id.get(answer.attempt_id)
            when = attempt.completed_at if attempt else None
            time_buckets[_resolve_time_bucket(when)] += 1
        for key, delta in (answer.spirit_delta or {}).items():
            if key in spirit_drift:
                spirit_drift[key] += int(delta or 0)
                row["spiritDelta"][key] += int(delta or 0)
                spirit_phase.setdefault(meta["phase"], {dim: 0 for dim in SPIRIT_KEYS})
                spirit_phase[meta["phase"]][key] += int(delta or 0)

    for row in scene_rows.values():
        attempt_count = len(row["attemptIds"])
        phase_entry = phase_rows.setdefault(
            row["phase"],
            {"phase": row["phase"], "sceneCount": 0, "wrongCount": 0, "attemptCount": 0, "heat": 0},
        )
        phase_entry["sceneCount"] += 1
        phase_entry["wrongCount"] += row["wrongCount"]
        phase_entry["attemptCount"] += attempt_count
        phase_entry["heat"] += row["wrongCount"] * 2 + max(attempt_count, row["answerCount"])

    scene_items = []
    for row in sorted(scene_rows.values(), key=lambda item: item["order"]):
        attempt_count = len(row.pop("attemptIds"))
        wrong_options = row.pop("wrongOptions")
        row["attemptCount"] = attempt_count
        row["errorRate"] = round((row["wrongCount"] / row["answerCount"]) * 100, 2) if row["answerCount"] else 0
        row["topWrongOptions"] = [{"label": label, "count": count} for label, count in wrong_options.most_common(3)]
        scene_items.append(row)

    phase_items = sorted(phase_rows.values(), key=lambda item: item["heat"], reverse=True)
    spirit_items = [
        {
            "phase": phase,
            **values,
        }
        for phase, values in spirit_phase.items()
    ]
    spirit_items.sort(key=lambda item: sum(abs(item[key]) for key in SPIRIT_KEYS), reverse=True)

    worst_scene = max(scene_items, key=lambda item: item["errorRate"], default=None)
    hottest_phase = max(phase_items, key=lambda item: item["heat"], default=None)
    peak_time = time_buckets.most_common(1)[0][0] if time_buckets else "暂无"
    return {
        "scenes": scene_items,
        "phases": phase_items,
        "errorTimeBuckets": [{"label": label, "count": time_buckets.get(label, 0)} for label in ["上午", "下午", "晚间", "深夜"]],
        "topWrongOptions": [{"sceneTitle": key[0], "optionLabel": key[1], "count": count} for key, count in wrong_option_counter.most_common(6)],
        "spiritDrift": {
            "total": spirit_drift,
            "byPhase": spirit_items,
        },
        "summary": {
            "worstScene": worst_scene["title"] if worst_scene else "暂无",
            "worstSceneRate": worst_scene["errorRate"] if worst_scene else 0,
            "hottestPhase": hottest_phase["phase"] if hottest_phase else "暂无",
            "peakTime": peak_time,
        },
    }


def _resolve_time_bucket(when):
    if not when:
        return "上午"
    hour = when.hour
    if 6 <= hour < 12:
        return "上午"
    if 12 <= hour < 18:
        return "下午"
    if 18 <= hour < 24:
        return "晚间"
    return "深夜"


def _build_classroom_roster_status(students):
    return [
        {"label": "已通过", "count": sum(1 for row in students if row.status == "approved")},
        {"label": "待审核", "count": sum(1 for row in students if row.status == "pending")},
        {"label": "已拒绝", "count": sum(1 for row in students if row.status == "rejected")},
    ]


def _build_story_publish_targets(binding_rows):
    classroom_ids = [row.classroom_id for row in binding_rows]
    classrooms = {row.id: row for row in Classroom.query.filter(Classroom.id.in_(classroom_ids)).all()} if classroom_ids else {}
    counter = Counter(row.classroom_id for row in binding_rows if row.status == "active")
    return [
        {
            "classroomId": classroom_id,
            "name": classrooms.get(classroom_id).name if classrooms.get(classroom_id) else f"班级 {classroom_id}",
            "bindingCount": count,
        }
        for classroom_id, count in counter.most_common()
    ]


def _build_classroom_recent_activities(classroom, students, bindings):
    activities = []
    for row in sorted(students, key=lambda item: item.updated_at or item.created_at, reverse=True)[:6]:
        activities.append(
            {
                "type": "student",
                "title": row.name,
                "subtitle": f"{classroom.name if classroom else '班级'} · {row.status}",
                "time": (row.updated_at or row.created_at).isoformat() if (row.updated_at or row.created_at) else None,
            }
        )
    for row in sorted(bindings, key=lambda item: item.updated_at or item.created_at, reverse=True)[:4]:
        activities.append(
            {
                "type": "binding",
                "title": f"班级投放 #{row.published_story_id}",
                "subtitle": f"{classroom.name if classroom else '班级'} · {row.status}",
                "time": (row.updated_at or row.created_at).isoformat() if (row.updated_at or row.created_at) else None,
            }
        )
    return sorted(activities, key=lambda item: item["time"] or "", reverse=True)[:10]


def _build_story_recent_activities(draft, sessions, published_rows, binding_rows):
    activities = []
    version_index = _build_draft_version_index(published_rows)
    if draft:
        activities.append(
            {
                "type": "draft",
                "title": draft.title,
                "subtitle": f"剧本状态 · {draft.status}",
                "time": draft.updated_at.isoformat() if draft.updated_at else None,
            }
        )
    for row in sessions[:4]:
        activities.append(
            {
                "type": "session",
                "title": row.title,
                "subtitle": f"工坊会话 · {row.session_type}",
                "time": (row.updated_at or row.created_at).isoformat() if (row.updated_at or row.created_at) else None,
            }
        )
    for row in published_rows[:4]:
        activities.append(
            {
                "type": "publish",
                "title": row.title,
                "subtitle": f"发布版本 v{version_index.get(row.id, 1)}",
                "time": (row.published_at or row.updated_at or row.created_at).isoformat() if (row.published_at or row.updated_at or row.created_at) else None,
            }
        )
    for row in binding_rows[:4]:
        activities.append(
            {
                "type": "binding",
                "title": f"投放班级 #{row.classroom_id}",
                "subtitle": f"发布版本 #{row.published_story_id}",
                "time": (row.updated_at or row.created_at).isoformat() if (row.updated_at or row.created_at) else None,
            }
        )
    return sorted(activities, key=lambda item: item["time"] or "", reverse=True)[:10]


def _build_overview_recent_activities(sessions, drafts, classrooms, students, published_rows, binding_rows):
    activities = []
    for row in sessions[:4]:
        activities.append({"type": "session", "title": row.title, "subtitle": "智能体工坊会话", "time": (row.updated_at or row.created_at).isoformat()})
    for row in drafts[:4]:
        activities.append({"type": "draft", "title": row.title, "subtitle": f"我的剧本 · {row.status}", "time": (row.updated_at or row.created_at).isoformat()})
    for row in classrooms[:3]:
        activities.append({"type": "classroom", "title": row["name"], "subtitle": "班级管理", "time": row["updatedAt"]})
    for row in students[:3]:
        activities.append({"type": "student", "title": row.name, "subtitle": f"加入班级 · {row.status}", "time": (row.updated_at or row.created_at).isoformat()})
    for row in published_rows[:3]:
        activities.append({"type": "publish", "title": row.title, "subtitle": "剧本发布", "time": (row.published_at or row.updated_at or row.created_at).isoformat()})
    for row in binding_rows[:3]:
        activities.append({"type": "binding", "title": f"发布 #{row.published_story_id}", "subtitle": f"投放班级 #{row.classroom_id}", "time": (row.updated_at or row.created_at).isoformat()})
    return sorted(activities, key=lambda item: item["time"] or "", reverse=True)[:12]


def _average_correct_rate(attempts):
    if not attempts:
        return 0
    values = [(item.science_correct / item.science_total) * 100 for item in attempts if item.science_total]
    return round(sum(values) / len(values), 2) if values else 0


def _average_spirits(attempts):
    if not attempts:
        return {key: 0 for key in SPIRIT_KEYS}
    totals = {key: 0 for key in SPIRIT_KEYS}
    for item in attempts:
        for key in SPIRIT_KEYS:
            totals[key] += int((item.spirit_scores or {}).get(key, 0))
    return {key: round(totals[key] / len(attempts), 2) for key in SPIRIT_KEYS}


def _serialize_attempt(item, include_student=False, include_last_option=False, include_story=False):
    story = StoryPublished.query.get(item.story_published_id)
    story_catalog = normalize_title_catalog((story.story_json or {}).get("titleCatalog")) if story else None
    title_meta = resolve_title_result_with_override(item.science_correct, item.science_total, item.spirit_scores or {}, item.title, catalog=story_catalog)
    payload = {
        "id": item.id,
        "storyId": item.story_published_id,
        "team": item.team,
        "scienceCorrect": item.science_correct,
        "scienceTotal": item.science_total,
        "spiritScores": item.spirit_scores,
        "title": item.title or title_meta["title"],
        "titleKey": title_meta["key"],
        "titleMeta": title_meta,
        "summary": item.result_summary,
        "completedAt": item.completed_at.isoformat() if item.completed_at else None,
    }
    if include_student:
        student = Student.query.get(item.student_id)
        classroom = Classroom.query.get(item.classroom_id)
        payload["student"] = student.name if student else f"学生{item.student_id}"
        payload["classroom"] = classroom.name if classroom else f"班级{item.classroom_id}"
        payload["topSpirit"] = _resolve_top_spirit(item.spirit_scores or {})
    if include_story:
        payload["storyTitle"] = story.title if story else f"剧本{item.story_published_id}"
    if include_last_option:
        last_answer = (
            StudentAttemptAnswer.query.filter_by(attempt_id=item.id)
            .order_by(StudentAttemptAnswer.answer_order.desc(), StudentAttemptAnswer.id.desc())
            .first()
        )
        payload["lastOption"] = last_answer.option_label if last_answer else "未记录"
    return payload


def _resolve_top_spirit(spirit_scores):
    if not spirit_scores:
        return "创新"
    return sorted(spirit_scores.items(), key=lambda pair: pair[1], reverse=True)[0][0]


def _build_student_accuracy(students, attempts):
    attempts_by_student = {}
    for item in attempts:
        attempts_by_student.setdefault(item.student_id, []).append(item)

    rows = []
    for student in students:
        current_attempts = attempts_by_student.get(student.id, [])
        values = [(item.science_correct / item.science_total) * 100 for item in current_attempts if item.science_total]
        rows.append(
            {
                "studentId": student.id,
                "studentName": student.name,
                "studentNo": student.student_no,
                "attemptCount": len(current_attempts),
                "averageCorrectRate": round(sum(values) / len(values), 2) if values else 0,
            }
        )
    return sorted(rows, key=lambda item: (-item["averageCorrectRate"], item["studentName"]))
