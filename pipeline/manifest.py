import hashlib
import json
import subprocess
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


def fingerprint(path: Path) -> dict[str, Any]:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return {
        "path": str(path.resolve()),
        "size_bytes": path.stat().st_size,
        "sha256": digest.hexdigest(),
    }


def git_revision(repository: Path) -> str | None:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=repository,
            check=True,
            capture_output=True,
            text=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return result.stdout.strip()


@dataclass
class StageRecord:
    name: str
    command: list[str]
    cwd: str
    output: str
    log: str
    status: str = "pending"
    started_at: str | None = None
    completed_at: str | None = None
    return_code: int | None = None
    output_artifact: dict[str, Any] | None = None


@dataclass
class RunManifest:
    run_id: str
    created_at: str
    status: str
    parameters: dict[str, Any]
    inputs: dict[str, dict[str, Any]]
    repositories: dict[str, dict[str, str | None]]
    stages: list[StageRecord] = field(default_factory=list)
    completed_at: str | None = None
    error: str | None = None

    def write(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = asdict(self)
        temporary = path.with_suffix(f"{path.suffix}.tmp")
        temporary.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        temporary.replace(path)
