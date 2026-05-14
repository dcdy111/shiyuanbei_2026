from __future__ import annotations


def build_skill_trace(name: str, root: str, steps: list[dict]) -> dict:
    return {
        "skill": {
            "name": name,
            "category": "local-kb-skill",
            "root": root,
        },
        "trace": steps,
    }

