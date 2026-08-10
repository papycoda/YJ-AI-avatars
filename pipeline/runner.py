import hashlib
import re
import shlex
import subprocess
import sys
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from pipeline.manifest import (
    RunManifest,
    StageRecord,
    fingerprint,
    git_revision,
    utc_now,
)


class PipelineError(RuntimeError):
    pass


SAFE_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


@dataclass(frozen=True)
class PipelineConfig:
    text: str
    artifact_root: Path = Path("artifacts")
    run_id: str | None = None
    face_video: Path | None = None
    source_image: Path | None = None
    driving_video: Path | None = None
    reference_audio: tuple[Path, ...] = field(default_factory=tuple)
    voice: str = "train_dotrice"
    preset: str = "fast"
    tortoise_repo: Path = Path("external/tortoise-tts")
    wav2lip_repo: Path = Path("Wav2Lip")
    first_order_repo: Path = Path("first-order-model")
    wav2lip_checkpoint: Path = Path("Wav2Lip/checkpoints/wav2lip.pth")
    fomm_checkpoint: Path | None = None
    fomm_config: Path = Path("first-order-model/config/vox-256.yaml")
    tts_python: str = sys.executable
    fomm_python: str = sys.executable
    wav2lip_python: str = sys.executable
    fomm_cpu: bool = False
    wav2lip_pads: tuple[int, int, int, int] = (0, 10, 0, 0)
    wav2lip_resize_factor: int = 1
    wav2lip_nosmooth: bool = False
    dry_run: bool = False


class PipelineRunner:
    def __init__(self, config: PipelineConfig):
        self.config = config
        self.project_root = Path(__file__).resolve().parents[1]
        self.run_id = config.run_id or self._new_run_id()
        self.run_dir = config.artifact_root.resolve() / self.run_id
        self.log_dir = self.run_dir / "logs"
        self.manifest_path = self.run_dir / "manifest.json"

    @staticmethod
    def _new_run_id() -> str:
        timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        return f"{timestamp}-{uuid.uuid4().hex[:8]}"

    def _validate(self) -> None:
        if not SAFE_RUN_ID.fullmatch(self.run_id):
            raise PipelineError(
                "Run ID may contain only letters, numbers, underscores, and hyphens"
            )
        if not self.config.text.strip():
            raise PipelineError("Text input is empty")
        if len(self.config.text) > 5000:
            raise PipelineError("Text input exceeds the 5,000-character batch limit")

        uses_face_video = self.config.face_video is not None
        uses_motion_transfer = (
            self.config.source_image is not None or self.config.driving_video is not None
        )
        if uses_face_video == uses_motion_transfer:
            raise PipelineError(
                "Provide either --face-video or both --source-image and --driving-video"
            )
        if uses_motion_transfer and not (
            self.config.source_image and self.config.driving_video and self.config.fomm_checkpoint
        ):
            raise PipelineError(
                "Motion transfer requires source image, driving video, and FOMM checkpoint"
            )

        required_files = [
            self.config.wav2lip_checkpoint,
            self.config.wav2lip_repo / "inference.py",
            self.config.wav2lip_repo
            / "face_detection"
            / "detection"
            / "sfd"
            / "s3fd.pth",
            self.config.tortoise_repo / "tortoise" / "api.py",
        ]
        if self.config.face_video:
            required_files.append(self.config.face_video)
        if self.config.source_image and self.config.driving_video and self.config.fomm_checkpoint:
            required_files.extend(
                [
                    self.config.source_image,
                    self.config.driving_video,
                    self.config.fomm_checkpoint,
                    self.config.fomm_config,
                    self.config.first_order_repo / "demo.py",
                ]
            )
        required_files.extend(self.config.reference_audio)
        missing = [str(path) for path in required_files if not path.resolve().is_file()]
        if missing:
            formatted = "\n".join(f"- {path}" for path in missing)
            raise PipelineError(f"Required pipeline files are missing:\n{formatted}")
        if self.config.wav2lip_resize_factor < 1:
            raise PipelineError("Wav2Lip resize factor must be at least 1")

    def _stage_commands(self, text_file: Path) -> list[StageRecord]:
        audio_output = self.run_dir / "speech.wav"
        tts_command = [
            self.config.tts_python,
            str(self.project_root / "pipeline" / "tts_stage.py"),
            "--tortoise-repo",
            str(self.config.tortoise_repo.resolve()),
            "--text-file",
            str(text_file),
            "--output",
            str(audio_output),
            "--voice",
            self.config.voice,
            "--preset",
            self.config.preset,
        ]
        for reference in self.config.reference_audio:
            tts_command.extend(["--reference-audio", str(reference.resolve())])

        stages = [
            StageRecord(
                name="tortoise_tts",
                command=tts_command,
                cwd=str(self.project_root),
                output=str(audio_output),
                log=str(self.log_dir / "tortoise_tts.log"),
            )
        ]

        face_input = self.config.face_video.resolve() if self.config.face_video else None
        if self.config.source_image and self.config.driving_video and self.config.fomm_checkpoint:
            animated_output = self.run_dir / "animated.mp4"
            fomm_command = [
                self.config.fomm_python,
                "demo.py",
                "--config",
                str(self.config.fomm_config.resolve()),
                "--checkpoint",
                str(self.config.fomm_checkpoint.resolve()),
                "--source_image",
                str(self.config.source_image.resolve()),
                "--driving_video",
                str(self.config.driving_video.resolve()),
                "--result_video",
                str(animated_output),
                "--relative",
                "--adapt_scale",
            ]
            if self.config.fomm_cpu:
                fomm_command.append("--cpu")
            stages.append(
                StageRecord(
                    name="first_order_motion",
                    command=fomm_command,
                    cwd=str(self.config.first_order_repo.resolve()),
                    output=str(animated_output),
                    log=str(self.log_dir / "first_order_motion.log"),
                )
            )
            face_input = animated_output

        assert face_input is not None
        final_output = self.run_dir / "result.mp4"
        wav2lip_command = [
            self.config.wav2lip_python,
            "inference.py",
            "--checkpoint_path",
            str(self.config.wav2lip_checkpoint.resolve()),
            "--face",
            str(face_input),
            "--audio",
            str(audio_output),
            "--outfile",
            str(final_output),
            "--pads",
            *(str(value) for value in self.config.wav2lip_pads),
            "--resize_factor",
            str(self.config.wav2lip_resize_factor),
        ]
        if self.config.wav2lip_nosmooth:
            wav2lip_command.append("--nosmooth")
        stages.append(
            StageRecord(
                name="wav2lip",
                command=wav2lip_command,
                cwd=str(self.config.wav2lip_repo.resolve()),
                output=str(final_output),
                log=str(self.log_dir / "wav2lip.log"),
            )
        )
        return stages

    def _manifest(self, stages: list[StageRecord]) -> RunManifest:
        inputs: dict[str, dict[str, object]] = {}
        for name, path in (
            ("face_video", self.config.face_video),
            ("source_image", self.config.source_image),
            ("driving_video", self.config.driving_video),
        ):
            if path:
                inputs[name] = fingerprint(path.resolve())
        for index, path in enumerate(self.config.reference_audio):
            inputs[f"reference_audio_{index}"] = fingerprint(path.resolve())

        repositories = {
            "tortoise_tts": {
                "path": str(self.config.tortoise_repo.resolve()),
                "revision": git_revision(self.config.tortoise_repo.resolve()),
            },
            "wav2lip": {
                "path": str(self.config.wav2lip_repo.resolve()),
                "revision": git_revision(self.config.wav2lip_repo.resolve()),
            },
        }
        if self.config.source_image:
            repositories["first_order_model"] = {
                "path": str(self.config.first_order_repo.resolve()),
                "revision": git_revision(self.config.first_order_repo.resolve()),
            }
        return RunManifest(
            run_id=self.run_id,
            created_at=utc_now(),
            status="planned" if self.config.dry_run else "running",
            parameters={
                "voice": self.config.voice,
                "preset": self.config.preset,
                "text_sha256": hashlib.sha256(self.config.text.encode("utf-8")).hexdigest(),
                "reference_audio_count": len(self.config.reference_audio),
                "uses_first_order_motion": self.config.source_image is not None,
                "wav2lip_pads": list(self.config.wav2lip_pads),
                "wav2lip_resize_factor": self.config.wav2lip_resize_factor,
                "wav2lip_nosmooth": self.config.wav2lip_nosmooth,
                "dry_run": self.config.dry_run,
            },
            inputs=inputs,
            repositories=repositories,
            stages=stages,
        )

    def _execute_stage(self, stage: StageRecord, manifest: RunManifest) -> None:
        stage.started_at = utc_now()
        stage.status = "running"
        manifest.write(self.manifest_path)
        log_path = Path(stage.log)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with log_path.open("w", encoding="utf-8") as log:
                log.write(f"$ {shlex.join(stage.command)}\n")
                log.flush()
                result = subprocess.run(
                    stage.command,
                    cwd=stage.cwd,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    text=True,
                    check=False,
                )
        except OSError as exc:
            stage.status = "failed"
            stage.completed_at = utc_now()
            raise PipelineError(f"Could not start stage {stage.name}: {exc}") from exc
        stage.return_code = result.returncode
        stage.completed_at = utc_now()
        if result.returncode != 0:
            stage.status = "failed"
            raise PipelineError(f"Stage {stage.name} failed; see {stage.log}")
        output = Path(stage.output)
        if not output.is_file():
            stage.status = "failed"
            raise PipelineError(f"Stage {stage.name} did not create {output}")
        stage.status = "completed"
        stage.output_artifact = fingerprint(output)

    def run(self) -> Path:
        self._validate()
        try:
            self.run_dir.mkdir(parents=True, exist_ok=False)
        except FileExistsError as exc:
            raise PipelineError(f"Run directory already exists: {self.run_dir}") from exc
        self.log_dir.mkdir(parents=True, exist_ok=True)
        text_file = self.run_dir / "input.txt"
        text_file.write_text(self.config.text.strip() + "\n", encoding="utf-8")
        stages = self._stage_commands(text_file)
        manifest = self._manifest(stages)
        manifest.write(self.manifest_path)

        if self.config.dry_run:
            for stage in stages:
                stage.status = "planned"
            manifest.completed_at = utc_now()
            manifest.write(self.manifest_path)
            return self.manifest_path

        try:
            for stage in stages:
                self._execute_stage(stage, manifest)
                manifest.write(self.manifest_path)
        except Exception as exc:
            manifest.status = "failed"
            manifest.error = str(exc)
            manifest.completed_at = utc_now()
            manifest.write(self.manifest_path)
            raise

        manifest.status = "completed"
        manifest.completed_at = utc_now()
        manifest.write(self.manifest_path)
        return self.run_dir / "result.mp4"
