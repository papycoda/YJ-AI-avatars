# YJ AI Avatars

A browser-based source-image studio and configurable batch pipeline for synthesized speech, optional avatar animation, and lip-synced video, backed by an async FastAPI media API.

YJ AI Avatars integrates Tortoise TTS, First Order Motion Model, and Wav2Lip as explicit stages. The pipeline records input hashes, pinned repository revisions, commands, logs, and output hashes for each run. Research-model checkpoints and compatible GPU environments are still required; this repository does not present the legacy models as a one-command modern deployment.

**Want to try it?** Follow the [`quickstart.md`](./quickstart.md) to launch the browser
interface, upload a portrait, customise its framing, and manage saved avatar images.

## Demo

No final generated video is committed yet. That is deliberate: the repository does not contain a clearly licensed, consent-safe set of voice and likeness inputs from which to publish one.

- [`merged.ipynb`](./merged.ipynb) is a clean notebook interface to the pipeline and contains no private Google Drive paths.
- [`demo.ipynb`](./demo.ipynb) preserves the pinned First Order Motion UI experiment without stale outputs.
- [`tortoise_tts.ipynb`](./tortoise_tts.ipynb) preserves the pinned Tortoise experiment without presenting an old stateful run as current evidence.
- [`docs/demo/README.md`](./docs/demo/README.md) defines the review checklist and expected files for a future consent-safe demo.

Until a real GPU run is reviewed and published, screenshots, quality claims, and runtime numbers would be speculative and are intentionally omitted.

## What It Does

The implemented batch paths are:

1. **Speech synthesis** — text plus a bundled Tortoise voice or consented reference clips produces a 24 kHz `speech.wav`.
2. **Optional image animation** — a source image plus driving video is passed to First Order Motion Model to produce `animated.mp4`. An existing face video can be used instead.
3. **Lip synchronization** — Wav2Lip consumes the selected face video and the Tortoise WAV to produce `result.mp4`.
4. **Run provenance** — each stage writes a log and updates `manifest.json` with configuration, input hashes, repository commits, commands, status, and output hashes.

The hand-offs that were manual in the original notebook are now wired by `runner.py`. The CLI invokes each research model with a separately configurable Python executable so incompatible legacy environments do not have to be forced into one process.

## Architecture

```mermaid
flowchart TD
    text["Text + permitted voice references"] --> tts["Tortoise TTS"]
    tts --> speech["speech.wav"]
    source["Source image + driving video"] --> fomm["First Order Motion Model"]
    fomm --> animated["animated.mp4"]
    face["Existing face video"] --> select["Select face input"]
    animated --> select
    speech --> wav2lip["Wav2Lip + S3FD"]
    select --> wav2lip
    wav2lip --> result["result.mp4 + manifest.json"]

    client["Browser studio / API client"] --> api["FastAPI picture API"]
    api --> filesystem["Filesystem store"]
    api --> mongodb["MongoDB via PyMongo Async"]
```

The batch pipeline and picture API are separate. There are no HTTP model-generation routes or background GPU workers.

## Voice / AI Pipeline

### Tortoise TTS

`pipeline/tts_stage.py` loads the pinned `jnordberg/tortoise-tts` source, reads either a named bundled voice or explicit reference-audio paths, and calls `tts_with_preset`. Torchaudio serializes the resulting waveform at 24 kHz.

Reference clips are loaded directly rather than copied into Tortoise's voice directory. This is a reference-conditioned TTS integration, not a claim of production voice cloning, speaker verification, or real-time synthesis.

### First Order Motion Model

When source-image mode is selected, the runner calls the pinned `demo.py` with a source image, driving video, dataset config, and checkpoint. Relative keypoint displacement and adaptive motion scale are enabled, and the resulting `animated.mp4` becomes Wav2Lip's face input.

This stage transfers broader face or object motion. It is not responsible for deriving mouth shapes from synthesized speech.

### Wav2Lip

The runner calls the pinned Wav2Lip `inference.py` with its model checkpoint, the selected face video, and Tortoise's generated WAV. S3FD performs face detection; Wav2Lip aligns mouth motion; the upstream script and FFmpeg write the final MP4.

Pads, resize factor, and face-detection smoothing can be adjusted from the CLI without editing notebook cells.

### Reproducibility and manifests

`models.lock.json` pins all four external source revisions and documents required checkpoint paths. `scripts/bootstrap_models.sh` initializes the gitlinks and pinned Tortoise checkout; `scripts/check_models.py` verifies sources and checkpoints.

Each run is isolated under `artifacts/<run-id>/`:

```text
input.txt
speech.wav
animated.mp4       # only when First Order Motion is used
result.mp4
manifest.json
logs/
```

See [`docs/model-runtime.md`](./docs/model-runtime.md) for environment separation, checkpoints, dry-run behavior, and the limits of reproducibility with the legacy model stacks.

## Backend

The FastAPI application now uses one CRUD contract across two selectable storage backends:

- `filesystem` is the default and stores images under `static/pictures` with metadata sidecars;
- `mongodb` stores metadata and image bytes in `avatardb.avatars` through PyMongo's native async client.

The project originally used Motor. It was migrated to [`pymongo.AsyncMongoClient`](https://www.mongodb.com/docs/languages/python/pymongo-driver/current/reference/migration/) because Motor is deprecated and MongoDB recommends PyMongo Async for async frameworks such as FastAPI.

Uploads use safe filenames, a configurable byte limit, declared MIME checks, and Pillow byte-level verification. Writes are atomic in filesystem mode. CORS origins are explicit and environment-configurable rather than wildcarded.

The root URL serves a dependency-free avatar studio for uploading, framing, rotating,
previewing, downloading, and deleting source images. The UI calls the same documented
picture endpoints and does not expose unimplemented model-generation controls.

### API

| Method | Path | Behavior |
| --- | --- | --- |
| `GET` | `/` | Opens the browser-based avatar image studio. |
| `GET` | `/health` | Checks the configured storage backend and returns 503 when unavailable. |
| `POST` | `/pictures/` | Validates and creates a JPEG or PNG; returns metadata or 409 if it exists. |
| `GET` | `/pictures/` | Lists stored image metadata. |
| `GET` | `/pictures/{filename}` | Returns the stored image bytes or 404. |
| `PUT` | `/pictures/{filename}` | Validates and atomically replaces an existing image, preserving creation time. |
| `DELETE` | `/pictures/{filename}` | Deletes an existing image and returns 204, or 404 when missing. |

There are intentionally no TTS, animation, lip-sync, or job endpoints until a real model environment has passed end-to-end verification.

## Tech Stack

| Technology | Role |
| --- | --- |
| Python 3.11 | API, pipeline orchestration, validation, and manifests |
| FastAPI / Pydantic | Typed media API, uploads, OpenAPI, and configuration |
| HTML / CSS / Canvas API | Browser-based portrait framing and image management |
| PyMongo Async / MongoDB | Non-blocking image and metadata persistence |
| Tortoise TTS / PyTorch / Torchaudio | Reference-conditioned speech generation and WAV output |
| First Order Motion Model | Source-image animation from driving motion |
| Wav2Lip / S3FD | Face detection and audio-driven lip synchronization |
| FFmpeg / OpenCV / ImageIO | Audio/video decoding, encoding, and muxing in upstream stages |
| Docker Compose | Reproducible FastAPI and MongoDB services |
| pytest / Ruff / GitHub Actions | API/pipeline tests, linting, notebook checks, and Compose validation |

## Running the API

### Local filesystem mode

```bash
git clone --recurse-submodules https://github.com/papycoda/YJ-AI-avatars.git
cd YJ-AI-avatars

python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
cp .env.example .env
uvicorn main:app --reload
```

Use `.venv\Scripts\Activate.ps1` on Windows PowerShell. API docs are available at `http://127.0.0.1:8000/docs`.

### Docker with MongoDB

```bash
docker compose up --build
```

Compose starts the API and a health-checked MongoDB service on an isolated network. The API remains available on port `8000`; MongoDB is not published to the host.

## Running the AI Pipeline

Initialize pinned sources:

```bash
bash scripts/bootstrap_models.sh
python scripts/check_models.py --repositories-only
```

Obtain the checkpoints described in `models.lock.json`, review their upstream terms, and then validate the full layout:

```bash
python scripts/check_models.py
```

Plan a direct face-video run without loading models:

```bash
python runner.py \
  --text-file inputs/script.txt \
  --face-video inputs/face.mp4 \
  --reference-audio inputs/reference-1.wav \
  --dry-run
```

Remove `--dry-run` after the stage-specific environments and checkpoints are ready. Use `--tts-python`, `--fomm-python`, and `--wav2lip-python` when the models require separate virtual environments.

For source-image animation, replace `--face-video` with:

```bash
--source-image inputs/source.png \
--driving-video inputs/driving.mp4 \
--fomm-checkpoint first-order-model/vox-cpk.pth.tar
```

## Testing

```bash
ruff check .
pytest
python scripts/validate_notebooks.py
docker compose config --quiet
```

The test suite covers filesystem CRUD, correct HTTP errors, filename/MIME/size validation, health checks, pipeline configuration, and the Tortoise → optional First Order Motion → Wav2Lip hand-offs. CI runs the same checks without downloading model weights.

## Project Status

This remains an experimental, batch-oriented generative-media project.

- The software-level pipeline hand-offs, validation, manifests, backend contract, and tests are implemented.
- External repositories are pinned and can be initialized reproducibly.
- A real Tortoise/Wav2Lip/First Order Motion inference run was not executed in this development environment because GPU runtimes and model checkpoints are not present.
- No consent-safe final demo artifact has been committed yet.
- The project does not claim real-time processing, streaming, low latency, distributed execution, production scalability, or deployment of the ML stages.
- The API has no authentication and should not be exposed to an untrusted network without an access-control layer.

## Engineering Challenges Addressed

- Replacing notebook-state hand-offs with explicit subprocess boundaries and configurable model environments.
- Separating TTS, motion transfer, and lip synchronization while composing their artifacts correctly.
- Capturing repository revisions, commands, hashes, logs, and failure state for reproducible media runs.
- Unifying filesystem and async MongoDB persistence behind one API contract.
- Hardening uploads against traversal, extension spoofing, invalid bytes, and unbounded payloads.
- Keeping model checkpoints and research licenses explicit rather than hiding them behind an unreliable installer.

## Responsible Use

Only use voice and likeness data with the subject's permission, and disclose synthetic media where it could be mistaken for a real recording. The root project is MIT-licensed, but upstream code, datasets, and checkpoints retain their own terms. In particular, review Wav2Lip's upstream restrictions before commercial use.

See [`SECURITY.md`](./SECURITY.md) for media-handling and deployment guidance.
