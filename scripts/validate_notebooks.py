import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN_REFERENCES = (
    "/content/gdrive/MyDrive",
    "WIN_20230204_16_11_00_Pro.mp4",
    "25secs.wav",
)


def main() -> int:
    failures = []
    for path in sorted(PROJECT_ROOT.glob("*.ipynb")):
        try:
            notebook = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            failures.append(f"{path.name}: invalid JSON ({exc})")
            continue
        if notebook.get("nbformat") != 4:
            failures.append(f"{path.name}: expected nbformat 4")
        source = "\n".join(
            "".join(cell.get("source", [])) for cell in notebook.get("cells", [])
        )
        for forbidden in FORBIDDEN_REFERENCES:
            if forbidden in source:
                failures.append(f"{path.name}: contains private runtime path {forbidden!r}")

    if failures:
        print("Notebook validation failed:")
        for failure in failures:
            print(f"- {failure}")
        return 1
    print("Notebook validation passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
