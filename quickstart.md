# Quickstart

You can open YJ Avatar Studio in a browser, upload a portrait, adjust its framing, and
save it to your avatar collection. You do not need MongoDB, a GPU, or model checkpoints
to use this interface.

## 1. Download the project

Install [Python 3.11](https://www.python.org/downloads/) and Git, then open PowerShell,
Terminal, or another command prompt:

```bash
git clone --recurse-submodules https://github.com/papycoda/YJ-AI-avatars.git
cd YJ-AI-avatars
```

## 2. Install and start it

### Windows PowerShell

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
Copy-Item .env.example .env
python -m uvicorn main:app --reload
```

If PowerShell blocks activation, run this once in the current window and activate again:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

### macOS or Linux

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
cp .env.example .env
python -m uvicorn main:app --reload
```

## 3. Open the interface

Visit <http://127.0.0.1:8000> in your browser.

From the interface you can:

- drag in a JPEG or PNG portrait;
- fill the frame or show the whole image;
- zoom, reposition, rotate, and choose a background colour;
- choose the saved avatar name;
- preview, download, or delete saved avatars.

Images are stored locally in `static/pictures` by default. Stop the app with `Ctrl+C`.

## Optional: use Docker and MongoDB

If Docker Desktop is installed, this starts the same browser interface with MongoDB
storage:

```bash
docker compose up --build
```

Open <http://127.0.0.1:8000>, then stop it later with `docker compose down`.

## About talking-video generation

The browser interface prepares and manages avatar source images. It does not pretend to
run the research models without their required GPU environments and checkpoints.

The repository also contains a batch pipeline for:

```text
text → Tortoise speech → optional image animation → Wav2Lip video
```

Engineers who want to reproduce that pipeline should continue with
[`docs/model-runtime.md`](./docs/model-runtime.md) and the
[`Running the AI Pipeline`](./README.md#running-the-ai-pipeline) section. That setup is
more involved because the pinned research projects have separate dependency and model
weight requirements.
