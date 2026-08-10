# Model runtime and reproducibility

The API environment and the three ML environments are intentionally separate. The research repositories were written against different Python, CUDA, PyTorch, NumPy, and media-library generations; forcing them into one environment recreates the stateful dependency conflicts visible in the original merged notebook.

## Source revisions

`models.lock.json` is the source of truth for repository commits and required checkpoint paths. Initialize and verify the source trees with:

```bash
bash scripts/bootstrap_models.sh
python scripts/check_models.py --repositories-only
```

The bootstrap script checks out:

| Component | Revision |
| --- | --- |
| Wav2Lip | `b9759a3467cb1b7519f1a3b91f5a84cb4bc1ae4a` |
| First Order Motion Model | `3d152de07e51dcd00358475c0defbf8f85b2ab3e` |
| First Order demo assets | `88b418dd68f1e03587014eb4aa4db6a8cf7d3e9f` |
| `jnordberg/tortoise-tts` | `5197904660a3d87ceae595ec6d4cd2f1c3a224b8` |

## Checkpoints

Checkpoint downloads are not silently automated because the upstream repositories and model weights have separate terms. Review those terms, obtain the files from the upstream projects, and place them at the paths in `models.lock.json`.

At minimum, the direct face-video pipeline requires:

- `Wav2Lip/checkpoints/wav2lip.pth`
- `Wav2Lip/face_detection/detection/sfd/s3fd.pth`

The image-animation path additionally requires a First Order Motion checkpoint, such as `first-order-model/vox-cpk.pth.tar`.

Validate the complete local model layout with:

```bash
python scripts/check_models.py
```

Tortoise downloads its model files when `TextToSpeech()` is initialized.

## Isolated Python executables

Create environments appropriate to each pinned upstream repository, install that repository's requirements, and pass their Python executables to the pipeline:

```bash
python runner.py \
  --text-file inputs/script.txt \
  --face-video inputs/face.mp4 \
  --tts-python .venv-tortoise/bin/python \
  --wav2lip-python .venv-wav2lip/bin/python
```

For source-image animation, also pass `--fomm-python`, `--source-image`, `--driving-video`, and `--fomm-checkpoint`.

The repository does not claim that the legacy research dependencies work on every modern Python/CUDA combination. Record the exact environment used for any portfolio demo, including Python, CUDA, GPU, PyTorch, FFmpeg, and wall-clock runtime.

## Dry-run verification

`--dry-run` validates every input, repository entry point, and checkpoint before model loading. It writes `artifacts/<run-id>/manifest.json`, including the exact stage commands and input/repository provenance.

The dry run proves wiring and configuration, not model inference quality. A successful portfolio result still requires a real GPU-backed execution whose generated artifacts are inspected.

## Pipeline order

The implemented batch paths are:

1. text plus a bundled voice or consented reference audio → Tortoise → `speech.wav`;
2. either an existing face video, or source image plus driving video → optional First Order Motion → `animated.mp4`;
3. face video plus `speech.wav` → Wav2Lip → `result.mp4`.

Each stage writes a separate log. Failures stop the pipeline and mark the run manifest as failed rather than continuing with a stale artifact.
