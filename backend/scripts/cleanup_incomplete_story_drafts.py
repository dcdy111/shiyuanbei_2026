from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
BACKUP_DIR = ROOT / "tmp" / "db_backups"

if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from app import create_app  # type: ignore  # noqa: E402
from app.api.routes import _delete_draft_with_relations, _draft_story_payload  # type: ignore  # noqa: E402
from app.extensions import db  # type: ignore  # noqa: E402
from app.models import StoryDraft  # type: ignore  # noqa: E402


def find_incomplete_drafts():
    rows = StoryDraft.query.order_by(StoryDraft.updated_at.desc(), StoryDraft.id.desc()).all()
    items = []
    for row in rows:
        payload = _draft_story_payload(row)
        scene_count = len(payload.get("scenes") or [])
        if scene_count > 0:
            continue
        items.append(
            {
                "id": row.id,
                "title": row.title,
                "status": row.status,
                "updatedAt": row.updated_at.isoformat() if row.updated_at else "",
                "storyId": payload.get("id"),
                "sceneCount": scene_count,
            }
        )
    return items


def write_backup(items):
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_path = BACKUP_DIR / f"incomplete-story-drafts-{timestamp}.json"
    backup_path.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    return backup_path


def cleanup(apply_changes: bool):
    app = create_app()
    with app.app_context():
        items = find_incomplete_drafts()
        backup_path = write_backup(items)
        if apply_changes:
            for item in items:
                draft = db.session.get(StoryDraft, item["id"])
                if draft:
                    _delete_draft_with_relations(draft)
            db.session.commit()
        return {
            "backupPath": str(backup_path),
            "count": len(items),
            "items": items,
            "applied": apply_changes,
        }


def main():
    parser = argparse.ArgumentParser(description="清理没有场景的历史残缺草稿。")
    parser.add_argument("--apply", action="store_true", help="真正执行删除；默认仅输出预览")
    args = parser.parse_args()

    result = cleanup(apply_changes=args.apply)
    print(f"backup: {result['backupPath']}")
    print(f"matched: {result['count']}")
    print(f"applied: {result['applied']}")
    for item in result["items"]:
        print(f"- {item['id']}\t{item['updatedAt']}\t{item['title']}\t scenes={item['sceneCount']}")


if __name__ == "__main__":
    main()
