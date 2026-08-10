import json
from pathlib import Path

import pytest

from pipeline import PipelineConfig, PipelineError, PipelineRunner


def touch(path: Path, content: bytes = b"fixture") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


def fake_model_tree(tmp_path: Path) -> dict[str, Path]:
    return {
        "face": touch(tmp_path / "inputs" / "face.mp4"),
        "wav2lip_repo": (tmp_path / "Wav2Lip"),
        "wav2lip_checkpoint": touch(tmp_path / "Wav2Lip" / "checkpoints" / "wav2lip.pth"),
        "s3fd": touch(
            tmp_path
            / "Wav2Lip"
            / "face_detection"
            / "detection"
            / "sfd"
            / "s3fd.pth"
        ),
        "inference": touch(tmp_path / "Wav2Lip" / "inference.py"),
        "tortoise_repo": (tmp_path / "external" / "tortoise-tts"),
        "tortoise_api": touch(
            tmp_path / "external" / "tortoise-tts" / "tortoise" / "api.py"
        ),
    }


def test_dry_run_wires_tts_output_into_wav2lip(tmp_path):
    tree = fake_model_tree(tmp_path)
    config = PipelineConfig(
        text="A reproducible avatar pipeline.",
        artifact_root=tmp_path / "artifacts",
        run_id="test-run",
        face_video=tree["face"],
        tortoise_repo=tree["tortoise_repo"],
        wav2lip_repo=tree["wav2lip_repo"],
        wav2lip_checkpoint=tree["wav2lip_checkpoint"],
        dry_run=True,
    )

    manifest_path = PipelineRunner(config).run()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    assert manifest["status"] == "planned"
    assert [stage["name"] for stage in manifest["stages"]] == ["tortoise_tts", "wav2lip"]
    tts_output = manifest["stages"][0]["output"]
    wav2lip_command = manifest["stages"][1]["command"]
    assert wav2lip_command[wav2lip_command.index("--audio") + 1] == tts_output
    assert manifest["inputs"]["face_video"]["sha256"]
    assert len(manifest["parameters"]["text_sha256"]) == 64


def test_motion_transfer_output_becomes_wav2lip_face_input(tmp_path):
    tree = fake_model_tree(tmp_path)
    source = touch(tmp_path / "inputs" / "source.png")
    driving = touch(tmp_path / "inputs" / "driving.mp4")
    fomm_repo = tmp_path / "first-order-model"
    fomm_script = touch(fomm_repo / "demo.py")
    fomm_config = touch(fomm_repo / "config" / "vox-256.yaml")
    fomm_checkpoint = touch(fomm_repo / "vox-cpk.pth.tar")

    config = PipelineConfig(
        text="Animate this source image.",
        artifact_root=tmp_path / "artifacts",
        run_id="motion-run",
        source_image=source,
        driving_video=driving,
        fomm_checkpoint=fomm_checkpoint,
        fomm_config=fomm_config,
        first_order_repo=fomm_script.parent,
        tortoise_repo=tree["tortoise_repo"],
        wav2lip_repo=tree["wav2lip_repo"],
        wav2lip_checkpoint=tree["wav2lip_checkpoint"],
        dry_run=True,
    )

    manifest = json.loads(PipelineRunner(config).run().read_text(encoding="utf-8"))
    assert [stage["name"] for stage in manifest["stages"]] == [
        "tortoise_tts",
        "first_order_motion",
        "wav2lip",
    ]
    motion_output = manifest["stages"][1]["output"]
    wav2lip_command = manifest["stages"][2]["command"]
    assert wav2lip_command[wav2lip_command.index("--face") + 1] == motion_output


def test_pipeline_rejects_incomplete_or_ambiguous_video_inputs(tmp_path):
    tree = fake_model_tree(tmp_path)
    base = dict(
        text="Invalid configuration",
        artifact_root=tmp_path / "artifacts",
        tortoise_repo=tree["tortoise_repo"],
        wav2lip_repo=tree["wav2lip_repo"],
        wav2lip_checkpoint=tree["wav2lip_checkpoint"],
        dry_run=True,
    )

    with pytest.raises(PipelineError, match="Provide either"):
        PipelineRunner(PipelineConfig(**base)).run()

    with pytest.raises(PipelineError, match="Motion transfer requires"):
        PipelineRunner(PipelineConfig(**base, source_image=tmp_path / "source.png")).run()

    with pytest.raises(PipelineError, match="Run ID"):
        PipelineRunner(
            PipelineConfig(**base, face_video=tree["face"], run_id="../../escape")
        ).run()
