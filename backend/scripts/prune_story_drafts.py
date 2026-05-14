from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from urllib.parse import parse_qs, urlparse

import pymysql


from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
BACKUP_DIR = ROOT / "tmp" / "db_backups"

if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from run import load_local_env  # type: ignore  # noqa: E402


def get_database_url() -> str:
    load_local_env()
    import os

    uri = os.getenv("DATABASE_URL", "").strip()
    if not uri:
        raise RuntimeError("DATABASE_URL 未配置")
    return uri


def backup_mysql(uri: str) -> Path:
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_path = BACKUP_DIR / f"mysql-prune-meta-{timestamp}.json"
    backup_path.write_text(
        json.dumps(
            {
                "database_uri": uri,
                "warning": "这是一次清理前的元信息记录，不是 MySQL 物理备份。",
                "created_at": datetime.now().isoformat(timespec="seconds"),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return backup_path


def backup_database(uri: str) -> Path:
    if uri.startswith("mysql+pymysql://"):
        return backup_mysql(uri)
    raise RuntimeError(f"暂不支持的数据库连接: {uri}")


def parse_mysql_uri(uri: str) -> dict:
    parsed = urlparse(uri)
    query = parse_qs(parsed.query)
    return {
        "host": parsed.hostname or "127.0.0.1",
        "port": parsed.port or 3306,
        "user": parsed.username or "",
        "password": parsed.password or "",
        "database": parsed.path.lstrip("/"),
        "charset": query.get("charset", ["utf8mb4"])[0],
    }


def prune_mysql(uri: str, keep: int) -> dict:
    backup_path = backup_mysql(uri)
    conn = pymysql.connect(**parse_mysql_uri(uri), autocommit=False)
    try:
        with conn.cursor() as cur:
            cur.execute("select id, title, updated_at from story_drafts order by updated_at desc, id desc")
            drafts = list(cur.fetchall())
            keep_ids = [row[0] for row in drafts[:keep]]
            delete_ids = [row[0] for row in drafts[keep:]]

            if delete_ids:
                placeholders = ",".join(["%s"] * len(delete_ids))
                cur.execute(f"select id from story_published where draft_id in ({placeholders})", delete_ids)
                published_ids = [row[0] for row in cur.fetchall()]

                if published_ids:
                    published_placeholders = ",".join(["%s"] * len(published_ids))
                    cur.execute(
                        f"select id from student_attempts where story_published_id in ({published_placeholders})",
                        published_ids,
                    )
                    attempt_ids = [row[0] for row in cur.fetchall()]

                    if attempt_ids:
                        attempt_placeholders = ",".join(["%s"] * len(attempt_ids))
                        cur.execute(
                            f"delete from student_attempt_answers where attempt_id in ({attempt_placeholders})",
                            attempt_ids,
                        )
                        cur.execute(f"delete from student_attempts where id in ({attempt_placeholders})", attempt_ids)

                    cur.execute(
                        f"delete from story_publish_bindings where published_story_id in ({published_placeholders})",
                        published_ids,
                    )
                    cur.execute(f"delete from story_assets where published_story_id in ({published_placeholders})", published_ids)
                    cur.execute(f"delete from story_published where id in ({published_placeholders})", published_ids)

                cur.execute(f"delete from story_assets where draft_id in ({placeholders})", delete_ids)
                cur.execute(f"delete from story_drafts where id in ({placeholders})", delete_ids)
                conn.commit()

            cur.execute("select id, title, updated_at from story_drafts order by updated_at desc, id desc")
            remaining = list(cur.fetchall())
            return {
                "database_uri": uri,
                "backup_path": str(backup_path),
                "total_before": len(drafts),
                "deleted_count": len(delete_ids),
                "total_after": len(remaining),
                "remaining": remaining,
            }
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def prune(keep: int) -> dict:
    if keep < 0:
        raise ValueError("keep 不能小于 0")
    uri = get_database_url()
    if uri.startswith("mysql+pymysql://"):
        return prune_mysql(uri, keep)
    raise RuntimeError(f"暂不支持的数据库连接: {uri}")


def main() -> None:
    parser = argparse.ArgumentParser(description="清理 story_drafts，只保留最近 N 条。")
    parser.add_argument("--keep", type=int, default=10, help="保留最近多少条草稿")
    args = parser.parse_args()

    result = prune(args.keep)
    print(f"数据库: {result['database_uri']}")
    print(f"备份信息: {result['backup_path']}")
    print(f"清理前: {result['total_before']} 条")
    print(f"已删除: {result['deleted_count']} 条")
    print(f"清理后: {result['total_after']} 条")
    print("保留草稿:")
    for draft_id, title, updated_at in result["remaining"]:
        print(f"- {draft_id}\t{updated_at}\t{title}")


if __name__ == "__main__":
    main()
