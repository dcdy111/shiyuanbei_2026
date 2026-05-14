from __future__ import annotations

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.services.knowledge_base import KnowledgeBaseService

KNOWLEDGE_ROOT = PROJECT_ROOT / "knowledge"
TEXTBOOKS_ROOT = KNOWLEDGE_ROOT / "textbooks"


def main() -> None:
    service = KnowledgeBaseService(KNOWLEDGE_ROOT)
    updated_files = 0
    updated_entries = 0

    for version_dir in sorted(path for path in TEXTBOOKS_ROOT.iterdir() if path.is_dir()):
        for volume_dir in sorted(path for path in version_dir.iterdir() if path.is_dir()):
            section_index_path = volume_dir / "section_index.json"
            if not section_index_path.exists():
                continue

            try:
                payload = json.loads(section_index_path.read_text(encoding="utf-8"))
            except Exception:
                continue

            if not isinstance(payload, list):
                continue

            changed = False
            for item in payload:
                if not isinstance(item, dict):
                    continue
                section_path = str(item.get("sectionPath", "")).replace("\\", "/")
                if not section_path:
                    continue
                if section_path.startswith("textbooks/"):
                    relative_path = section_path[len("textbooks/") :]
                else:
                    relative_path = section_path
                section_dir = TEXTBOOKS_ROOT / Path(relative_path)
                if not section_dir.exists():
                    continue
                points = service._extract_knowledge_points_from_section(section_dir)  # noqa: SLF001
                current_points = [str(point).strip() for point in (item.get("knowledgePoints") or []) if str(point).strip()]
                if current_points == points:
                    continue
                item["knowledgePoints"] = points
                changed = True
                updated_entries += 1

            if changed:
                section_index_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                updated_files += 1

    print(json.dumps({"updatedFiles": updated_files, "updatedEntries": updated_entries}, ensure_ascii=False))


if __name__ == "__main__":
    main()
