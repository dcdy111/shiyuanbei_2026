from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from sqlalchemy import delete


ROOT = Path(__file__).resolve().parents[2]
BACKUP_DIR = ROOT / "tmp" / "db_backups"
TEST_KEYWORDS = ("测试", "演示", "自动化", "浏览器", "DEL")

if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from app import create_app  # type: ignore  # noqa: E402
from app.extensions import db  # type: ignore  # noqa: E402
from app.models import Classroom, Student, StoryPublishBinding, StudentAttempt  # type: ignore  # noqa: E402


def is_test_classroom(row: Classroom) -> bool:
    name = row.name or ""
    code = row.class_code or ""
    return any(keyword in name or keyword in code for keyword in TEST_KEYWORDS)


def collect_candidates() -> list[dict]:
    rows = Classroom.query.order_by(Classroom.id.asc()).all()
    items: list[dict] = []
    for row in rows:
        if not is_test_classroom(row):
            continue
        student_count = Student.query.filter_by(classroom_id=row.id).count()
        binding_count = StoryPublishBinding.query.filter_by(classroom_id=row.id).count()
        attempt_count = StudentAttempt.query.filter_by(classroom_id=row.id).count()
        items.append(
            {
                "id": row.id,
                "name": row.name,
                "classCode": row.class_code,
                "status": row.status,
                "studentCount": student_count,
                "bindingCount": binding_count,
                "attemptCount": attempt_count,
                "deletable": student_count == 0 and binding_count == 0 and attempt_count == 0,
            }
        )
    return items


def write_backup(items: list[dict]) -> Path:
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_path = BACKUP_DIR / f"test-classrooms-{timestamp}.json"
    backup_path.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    return backup_path


def cleanup(apply_changes: bool) -> dict:
    app = create_app()
    with app.app_context():
        items = collect_candidates()
        backup_path = write_backup(items)
        deleted_ids: list[int] = []
        skipped_ids: list[int] = []

        if apply_changes:
            deletable_ids = [item["id"] for item in items if item["deletable"]]
            skipped_ids = [item["id"] for item in items if not item["deletable"]]
            if deletable_ids:
                db.session.execute(delete(Classroom).where(Classroom.id.in_(deletable_ids)))
                deleted_ids = list(deletable_ids)
            db.session.commit()

        return {
            "backupPath": str(backup_path),
            "matched": len(items),
            "deleted": deleted_ids,
            "skipped": skipped_ids,
            "items": items,
            "applied": apply_changes,
        }


def main():
    parser = argparse.ArgumentParser(description="清理班级源数据中的测试班级，仅保留正式班级。")
    parser.add_argument("--apply", action="store_true", help="真正执行删除；默认仅输出预览")
    args = parser.parse_args()

    result = cleanup(apply_changes=args.apply)
    print(f"backup: {result['backupPath']}")
    print(f"matched: {result['matched']}")
    print(f"applied: {result['applied']}")
    print(f"deleted: {','.join(map(str, result['deleted'])) if result['deleted'] else '-'}")
    print(f"skipped: {','.join(map(str, result['skipped'])) if result['skipped'] else '-'}")
    for item in result["items"]:
        print(
            f"- {item['id']}\t{item['name']}\t{item['classCode']}\t"
            f"students={item['studentCount']}\tbindings={item['bindingCount']}\t"
            f"attempts={item['attemptCount']}\tdeletable={item['deletable']}"
        )


if __name__ == "__main__":
    main()
