import argparse
import os
import sys
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate a WAV with the pinned Tortoise API")
    parser.add_argument("--tortoise-repo", type=Path, required=True)
    parser.add_argument("--text-file", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--voice", default="train_dotrice")
    parser.add_argument("--reference-audio", type=Path, action="append", default=[])
    parser.add_argument(
        "--preset",
        choices=["ultra_fast", "fast", "standard", "high_quality"],
        default="fast",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    repository = args.tortoise_repo.resolve()
    text_file = args.text_file.resolve()
    output = args.output.resolve()
    reference_audio = [path.resolve() for path in args.reference_audio]
    if not (repository / "tortoise" / "api.py").is_file():
        raise SystemExit(f"Tortoise repository is invalid: {repository}")

    sys.path.insert(0, str(repository))
    os.chdir(repository)

    import torch  # noqa: PLC0415
    import torchaudio  # noqa: PLC0415
    from tortoise.api import TextToSpeech  # noqa: PLC0415
    from tortoise.utils.audio import load_audio, load_voice  # noqa: PLC0415

    text = text_file.read_text(encoding="utf-8").strip()
    if not text:
        raise SystemExit("Text input is empty")

    if reference_audio:
        voice_samples = [load_audio(str(path), 22050) for path in reference_audio]
        conditioning_latents = None
    else:
        voice_samples, conditioning_latents = load_voice(args.voice)

    synthesizer = TextToSpeech()
    with torch.inference_mode():
        generated = synthesizer.tts_with_preset(
            text,
            voice_samples=voice_samples,
            conditioning_latents=conditioning_latents,
            preset=args.preset,
        )

    output.parent.mkdir(parents=True, exist_ok=True)
    torchaudio.save(str(output), generated.squeeze(0).cpu(), 24000)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
