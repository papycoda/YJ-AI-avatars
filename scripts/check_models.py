import argparse
import json
import subprocess
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def git_revision(path: Path) -> str | None:
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=path,
        capture_output=True,
        text=True,
        check=False,
    )
    return result.stdout.strip() if result.returncode == 0 else None


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Validate pinned model repositories and checkpoints"
    )
    parser.add_argument("--repositories-only", action="store_true")
    args = parser.parse_args()

    lock = json.loads((PROJECT_ROOT / "models.lock.json").read_text(encoding="utf-8"))
    failures = []
    for name, expected in lock["repositories"].items():
        path = PROJECT_ROOT / expected["path"]
        actual = git_revision(path) if path.is_dir() else None
        if actual != expected["commit"]:
            failures.append(
                f"{name}: expected {expected['commit']} at {path}, found {actual or 'missing'}"
            )

    if not args.repositories_only:
        for name, expected in lock["checkpoints"].items():
            if expected.get("required") and not (PROJECT_ROOT / expected["path"]).is_file():
                failures.append(f"{name}: missing required checkpoint {expected['path']}")

    if failures:
        print("Model validation failed:")
        for failure in failures:
            print(f"- {failure}")
        return 1
    print("Model validation passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
