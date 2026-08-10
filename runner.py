import argparse
from pathlib import Path

from pipeline import PipelineConfig, PipelineError, PipelineRunner


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run Tortoise TTS, optional First Order Motion, and Wav2Lip as one batch"
    )
    text_group = parser.add_mutually_exclusive_group(required=True)
    text_group.add_argument("--text")
    text_group.add_argument("--text-file", type=Path)

    video_group = parser.add_mutually_exclusive_group(required=True)
    video_group.add_argument("--face-video", type=Path)
    video_group.add_argument("--source-image", type=Path)
    parser.add_argument("--driving-video", type=Path)

    parser.add_argument("--reference-audio", type=Path, action="append", default=[])
    parser.add_argument("--voice", default="train_dotrice")
    parser.add_argument(
        "--preset",
        choices=["ultra_fast", "fast", "standard", "high_quality"],
        default="fast",
    )
    parser.add_argument("--artifact-root", type=Path, default=Path("artifacts"))
    parser.add_argument("--run-id")

    parser.add_argument("--tortoise-repo", type=Path, default=Path("external/tortoise-tts"))
    parser.add_argument("--wav2lip-repo", type=Path, default=Path("Wav2Lip"))
    parser.add_argument("--first-order-repo", type=Path, default=Path("first-order-model"))
    parser.add_argument(
        "--wav2lip-checkpoint",
        type=Path,
        default=Path("Wav2Lip/checkpoints/wav2lip.pth"),
    )
    parser.add_argument("--fomm-checkpoint", type=Path)
    parser.add_argument(
        "--fomm-config",
        type=Path,
        default=Path("first-order-model/config/vox-256.yaml"),
    )
    parser.add_argument("--tts-python", default="python")
    parser.add_argument("--fomm-python", default="python")
    parser.add_argument("--wav2lip-python", default="python")
    parser.add_argument("--fomm-cpu", action="store_true")
    parser.add_argument("--wav2lip-pads", type=int, nargs=4, default=(0, 10, 0, 0))
    parser.add_argument("--wav2lip-resize-factor", type=int, default=1)
    parser.add_argument("--wav2lip-nosmooth", action="store_true")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate inputs and write the exact stage plan without running the models",
    )
    return parser


def main() -> int:
    args = build_parser().parse_args()
    if args.text_file:
        text = args.text_file.read_text(encoding="utf-8")
    else:
        text = args.text

    config = PipelineConfig(
        text=text,
        artifact_root=args.artifact_root,
        run_id=args.run_id,
        face_video=args.face_video,
        source_image=args.source_image,
        driving_video=args.driving_video,
        reference_audio=tuple(args.reference_audio),
        voice=args.voice,
        preset=args.preset,
        tortoise_repo=args.tortoise_repo,
        wav2lip_repo=args.wav2lip_repo,
        first_order_repo=args.first_order_repo,
        wav2lip_checkpoint=args.wav2lip_checkpoint,
        fomm_checkpoint=args.fomm_checkpoint,
        fomm_config=args.fomm_config,
        tts_python=args.tts_python,
        fomm_python=args.fomm_python,
        wav2lip_python=args.wav2lip_python,
        fomm_cpu=args.fomm_cpu,
        wav2lip_pads=tuple(args.wav2lip_pads),
        wav2lip_resize_factor=args.wav2lip_resize_factor,
        wav2lip_nosmooth=args.wav2lip_nosmooth,
        dry_run=args.dry_run,
    )
    try:
        result = PipelineRunner(config).run()
    except PipelineError as exc:
        raise SystemExit(f"Pipeline error: {exc}") from exc
    print(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
