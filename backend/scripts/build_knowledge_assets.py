from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "storage" / "generated_textbook_previews"
WORKBOOK_DIR = ROOT / "materials" / "textbook_workbooks"


def get_workbook_paths():
    preferred = sorted(WORKBOOK_DIR.glob("内容载体（*）(1).xlsx"))
    if preferred:
        return preferred
    return sorted(ROOT.glob("内容载体（*）(1).xlsx"))


def build_excel_previews():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    workbook_paths = get_workbook_paths()
    generated = []
    for workbook in workbook_paths:
        preview_name = workbook.stem.replace("内容载体", "教材预览") + ".csv"
        preview_path = OUTPUT / preview_name
        df = pd.read_excel(workbook, nrows=30)
        df.to_csv(preview_path, index=False, encoding="utf-8-sig")
        generated.append(preview_path)
    return generated


if __name__ == "__main__":
    previews = build_excel_previews()
    print("generated previews:")
    for path in previews:
        print(path)
