# Quickstart

The FastAPI picture API can run locally without model checkpoints. The talking-avatar
pipeline is a separate batch workflow and requires pinned research repositories, model
weights, media inputs, and compatible ML environments.

## Prerequisites

- Git
- Python 3.11 or 3.12
- Docker Desktop with Compose, only if you want the MongoDB setup
- FFmpeg, compatible PyTorch/CUDA environments, and model checkpoints for AI inference

## Run the API locally

Clone the repository and enter it:

```bash
git clone --recurse-submodules https://github.com/papycoda/YJ-AI-avatars.git
cd YJ-AI-avatars
```

### Windows PowerShell

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
Copy-Item .env.example .env
python -m uvicorn main:app --reload
```

### macOS or Linux

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
cp .env.example .env
python -m uvicorn main:app --reload
```

The default configuration uses filesystem storage under `static/pictures`; MongoDB is
not required. Verify the service at:

- API health: <http://127.0.0.1:8000/health>
- Interactive API documentation: <http://127.0.0.1:8000/docs>

Stop the development server with `Ctrl+C`.

## Run the API with MongoDB

With Docker Desktop running:

```bash
docker compose up --build
```

This starts the API on <http://127.0.0.1:8000> and MongoDB on an internal Compose
network. MongoDB is not exposed as a host port. Stop the services with:

```bash
docker compose down
```

## Prepare the AI pipeline

The pipeline cannot run from a fresh clone until its external sources and checkpoints
are present. On Windows PowerShell, initialize the pinned sources with:

```powershell
git submodule update --init --recursive
git clone https://github.com/jnordberg/tortoise-tts.git external/tortoise-tts
git -C external/tortoise-tts checkout 5197904660a3d87ceae595ec6d4cd2f1c3a224b8
python scripts/check_models.py --repositories-only
```

On macOS, Linux, Git Bash, or WSL, the bootstrap script performs the same setup:

```bash
bash scripts/bootstrap_models.sh
```

Next, review upstream model terms and place the required weights at the paths recorded
in [`models.lock.json`](./models.lock.json). A face-video run requires:

- `Wav2Lip/checkpoints/wav2lip.pth`
- `Wav2Lip/face_detection/detection/sfd/s3fd.pth`

Source-image animation additionally requires a First Order Motion checkpoint, such as
`first-order-model/vox-cpk.pth.tar`. Validate the complete layout:

```bash
python scripts/check_models.py
```

Create model-specific Python environments using the pinned upstream instructions. The
legacy model stacks may require different Python, PyTorch, CUDA, and NumPy versions;
the root API environment is not presented as a shared inference environment.

## Plan a pipeline run

Given an existing face video and text file, `--dry-run` validates the inputs and writes
the exact stage commands to `artifacts/<run-id>/manifest.json` without loading models:

```bash
python runner.py \
  --text-file inputs/script.txt \
  --face-video inputs/face.mp4 \
  --reference-audio inputs/reference.wav \
  --tts-python /path/to/tortoise/python \
  --wav2lip-python /path/to/wav2lip/python \
  --dry-run
```

In PowerShell, enter the command on one line or replace each trailing `\` with a
backtick. Remove `--dry-run` only after the real model environments and checkpoints
validate successfully.

For source-image animation, use `--source-image`, `--driving-video`,
`--fomm-checkpoint`, and `--fomm-python` instead of `--face-video`.

See [`docs/model-runtime.md`](./docs/model-runtime.md) for checkpoint details,
environment separation, pipeline artifacts, and current reproduction limits.

## Run repository checks

After installing the development dependencies:

```bash
ruff check .
pytest
python scripts/validate_notebooks.py
docker compose config --quiet
```

The final Compose command requires Docker. Tests and dry runs do not perform GPU
inference or verify generated-media quality.
