# YJ AI Avatars

An experimental talking-avatar project that explores speech synthesis, image animation, and video lip synchronization with Python and GPU-backed Colab notebooks.

The repository brings together Tortoise TTS, First Order Motion Model, and Wav2Lip experiments, plus a separate FastAPI/MongoDB prototype for managing avatar images. It demonstrates the individual media stages and records successful TTS and lip-sync runs, but it is **not** a single automated text-to-avatar service in its current form.

## Demo

The repository contains executed notebooks rather than a committed final demo video:

| Artifact | What is verifiable in the repository |
| --- | --- |
| [`tortoise_tts.ipynb`](./tortoise_tts.ipynb) | Tortoise setup, bundled-voice synthesis, custom reference-audio conditioning, and persisted generated-audio players |
| [`demo.ipynb`](./demo.ipynb) | An interactive Colab UI for choosing a source image and driving video, running First Order Motion Model, previewing the result, and downloading an MP4 |
| [`merged.ipynb`](./merged.ipynb) | A combined experiment log with persisted Tortoise audio and a completed Wav2Lip inference log that writes `results/result_voice.mp4` |

No generated MP4, final talking-avatar screenshot, or standalone generated WAV is committed. The Wav2Lip output is evidenced by notebook logs, not by a playable video asset. `static/pictures/R.jpg` is a sample image served by the backend and is not presented as model output.

## What It Does

The project explores four related workflows:

1. **Text to speech** — Tortoise converts text into a 24 kHz WAV, conditioned either on a bundled voice or on uploaded reference clips.
2. **Image animation** — First Order Motion Model transfers motion from a driving video to a source image and encodes the predicted frames as an MP4. For selected inputs, the notebook remuxes the driving video's audio into that output.
3. **Lip synchronization** — Wav2Lip takes a face video and an audio file, detects faces with S3FD, and generates a new video whose mouth motion follows the supplied audio.
4. **Picture management** — FastAPI exposes routes for listing, serving, replacing, and deleting files under `static/pictures`, alongside an incomplete MongoDB upload path.

The intended high-level flow is **text → synthesized speech → animated or recorded face video → lip-synced video**.

However, the hand-offs are manual. In `merged.ipynb`, the final Wav2Lip command uses a hard-coded Google Drive video and WAV; it does not consume the Tortoise-generated WAV or First Order Motion output produced earlier in the notebook.

## Architecture

```mermaid
flowchart TD
    subgraph notebooks["Colab / notebook experiments"]
        text["Text + voice references"] --> tts["Tortoise TTS"]
        tts --> wav["Generated WAV (24 kHz)"]
        motion_input["Source image + driving video"] --> fomm["First Order Motion Model"]
        fomm --> motion_video["Motion-transferred MP4"]
        drive_media["Hard-coded Drive video + WAV"] --> wav2lip["Wav2Lip + S3FD"]
        wav2lip --> synced["results/result_voice.mp4"]
        wav -. "manual / intended hand-off" .-> wav2lip
        motion_video -. "manual / intended hand-off" .-> wav2lip
    end

    subgraph backend["Separate backend prototype"]
        client["HTTP client"] --> api["FastAPI picture routes"]
        api --> files["static/pictures"]
        api -. "POST attempt" .-> mongo["MongoDB via Motor"]
    end
```

Dashed notebook edges represent intended or manual composition, not an implemented in-code pipeline. The FastAPI application does not invoke any of the ML models.

## Voice / AI Pipeline

### Tortoise TTS: speech generation

The Tortoise notebooks clone [`jnordberg/tortoise-tts`](https://github.com/jnordberg/tortoise-tts), instantiate `TextToSpeech`, and use `load_voice` to obtain voice samples and conditioning latents. `tts_with_preset` generates a waveform from the selected text and the notebook writes it with Torchaudio at 24 kHz.

Two paths are demonstrated:

- a bundled Tortoise voice (`train_dotrice`); and
- uploaded WAV reference clips stored under `tortoise/voices/custom` and used for speaker-conditioned synthesis.

This is best described as an experiment in reference-conditioned TTS. The repository does not expose it through an API, stream audio, benchmark latency, or provide a production voice-cloning workflow.

### First Order Motion Model: image animation

The First Order Motion notebook loads a dataset-specific generator and keypoint detector, center-crops the source image, resizes inputs to 256×256, and reads every frame from the driving video. `make_animation` transfers the driving keypoint motion to the source appearance, after which ImageIO and FFmpeg encode the predictions and optionally preserve the driving audio.

This stage controls broader face or object motion. It is separate from lip synchronization: it follows a driving video's motion rather than deriving mouth shapes from synthesized speech.

### Wav2Lip: audio-driven lip synchronization

The merged notebook clones [`Rudrabha/Wav2Lip`](https://github.com/Rudrabha/Wav2Lip), installs its dependencies from a separate Google Drive copy, places `wav2lip.pth` under `checkpoints/`, and downloads the S3FD face detector checkpoint. Its final command supplies a face video and a WAV to `inference.py`; the persisted output shows CUDA inference completing and FFmpeg writing `results/result_voice.mp4`.

Wav2Lip modifies the mouth region to match the audio. It does not synthesize the speech and it is not the component responsible for full-image motion transfer.

### What is and is not orchestrated

`merged.ipynb` collects all three model experiments in one notebook, but its execution counts and paths reflect a stateful Colab session rather than a clean top-to-bottom workflow. `runner.py` is an orchestration sketch for two placeholder notebooks named `Notebook_1.ipynb` and `Notebook_2.ipynb`; those files do not exist, the supplied cell lists are not used correctly, and the script is not connected to the notebooks in this repository.

## Backend

`main.py` creates a FastAPI application, enables permissive CORS, mounts `static/` at `/static`, and defines picture-management routes. The filesystem routes and MongoDB helpers currently represent two inconsistent persistence approaches.

### FastAPI routes

| Method | Path | Current source behavior |
| --- | --- | --- |
| `POST` | `/pictures/` | Validates a `jpg`, `jpeg`, or `png` filename and attempts a MongoDB insert. This path currently fails because the API model provides only `file`, while the database helper expects `_id`, `name`, and `data`. |
| `GET` | `/pictures/` | Lists filenames in `static/pictures`, creating the directory if needed. |
| `GET` | `/pictures/{filename}` | Returns the matching file with `FileResponse`, or a 404 when it does not exist. |
| `PUT` | `/pictures/{filename}` | Replaces an existing filesystem image with an uploaded `jpg`, `jpeg`, or `png`. Missing files are intended to return 404, but the broad exception handler converts that error to 500. |
| `DELETE` | `/pictures/{filename}` | Deletes an existing filesystem image. Missing files are likewise converted from the intended 404 to 500. |
| `GET` | `/static/pictures/{filename}` | Serves stored images through the mounted static directory. |

There are no API routes for TTS, animation, lip-sync, job status, or generated-media download.

### MongoDB and Motor

`database.py` creates an `AsyncIOMotorClient` for `mongodb://localhost:27017/` and uses the `avatardb.avatars` collection. The async helpers use `await` for inserts, updates, and deletes, and `async for` over a query cursor.

The intended MongoDB document shape is:

```python
{
    "_id": str,
    "name": str,
    "data": bytes,
}
```

Only `create_avatar` is called by the FastAPI application. `fetch_all_avatars`, `update_avatar`, and `delete_avatar` are imported but not wired to routes, while the list/read/update/delete endpoints operate on the filesystem instead.

## Tech Stack

| Technology | Role in this repository |
| --- | --- |
| Python | API, notebook orchestration, model inference, and media handling |
| FastAPI / Starlette / Pydantic | Picture API, upload types, file responses, static serving, and CORS |
| MongoDB / Motor | Prototype asynchronous avatar-document persistence |
| PyTorch / Torchaudio | Tortoise and vision-model inference; WAV serialization |
| Tortoise TTS | Text-to-speech and reference-audio conditioning |
| First Order Motion Model | Source-image animation from driving-video motion |
| Wav2Lip / S3FD | Face detection and audio-driven mouth synchronization |
| OpenCV / ImageIO / FFmpeg / scikit-image | Frame decoding, resizing, video encoding, and audio remuxing |
| Jupyter / Google Colab / ipywidgets | GPU experiments and interactive notebook UI |
| Docker Compose | Intended local MongoDB service only; the current Compose file is incomplete |

## Running the Project

### Current setup

There is no reproducible one-command setup. The root has no `requirements.txt`, `pyproject.toml`, Dockerfile, or environment lock, and the three gitlink directories have no `.gitmodules` mappings.

The intended local API entry point can be explored manually with a local MongoDB server on port `27017`:

```bash
git clone https://github.com/papycoda/YJ-AI-avatars.git
cd YJ-AI-avatars

python -m venv .venv
source .venv/bin/activate
python -m pip install fastapi uvicorn motor python-multipart
uvicorn main:app --reload
```

On Windows PowerShell, activate the environment with `.venv\Scripts\Activate.ps1` instead. These unpinned installs are illustrative, not a verified lockfile-based build. The server can expose the filesystem reads and mutations, but `POST /pictures/` remains broken for the model mismatch described above.

`docker-compose.yml` is intended to start MongoDB with a local data volume and port `27017`, but it references a `mongo` network that is not defined at the top level. It should not be treated as a working setup command in its present form.

For the ML experiments, open the notebooks in a GPU-enabled Colab runtime. They contain their own clone/install cells, but they were written around a 2023 environment and should be treated as experiment records rather than guaranteed clean-run notebooks.

### What is required for full reproduction

A reproducible end-to-end run still requires:

- pinned Python, CUDA, PyTorch, and package versions that are compatible across all three model repositories;
- explicit dependency declarations for the FastAPI application;
- valid submodule mappings or documented clones for the exact gitlink commits:
  - [Wav2Lip `b9759a3`](https://github.com/Rudrabha/Wav2Lip/tree/b9759a3467cb1b7519f1a3b91f5a84cb4bc1ae4a),
  - [First Order Motion Model `3d152de`](https://github.com/AliaksandrSiarohin/first-order-model/tree/3d152de07e51dcd00358475c0defbf8f85b2ab3e), and
  - [First Order Motion demo assets `88b418d`](https://github.com/graphemecluster/first-order-model-demo/tree/88b418dd68f1e03587014eb4aa4db6a8cf7d3e9f);
- a Wav2Lip inference checkpoint at `Wav2Lip/checkpoints/wav2lip.pth` and the S3FD checkpoint at `Wav2Lip/face_detection/detection/sfd/s3fd.pth`;
- a compatible First Order Motion config and checkpoint, such as `config/vox-256.yaml` and `vox-cpk.pth.tar`;
- the Tortoise model downloads triggered by `TextToSpeech()` plus reference WAVs for custom conditioning;
- replacement inputs for the private Google Drive files referenced by `merged.ipynb`; and
- an explicit orchestration step that passes generated audio/video between models and records the final artifact.

## Project Status

This is an experimental prototype and integration study, not a deployed application.

- Tortoise generation is executed and its audio is persisted inside the notebooks.
- First Order Motion has a substantial interactive demo implementation, but no generated video is committed.
- Wav2Lip has a successful recorded inference run, but its source media are external and its resulting MP4 is not committed.
- The ML notebooks and FastAPI application are separate; an HTTP client cannot request a talking-avatar generation job.
- Model inference is batch-oriented. The repository does not implement real-time processing, streaming, queues, distributed workers, latency targets, or production deployment.
- The backend has no authentication, tests, dependency lock, upload-size limits, or unified persistence model.

## Engineering Challenges Explored

- Integrating speech, motion-transfer, and lip-sync models with different checkpoints and dependency constraints.
- Converting model tensors and predicted frames into usable WAV and MP4 artifacts.
- Preserving frame rate and remuxing audio while moving between OpenCV, ImageIO, and FFmpeg.
- Conditioning speech generation on reference audio and separating that responsibility from visual synchronization.
- Prototyping asynchronous MongoDB operations alongside a FastAPI media API.
- Working with GPU-oriented Colab environments and large external model weights.

## Responsible Use and Dependency Terms

Only use voice and likeness data with the subject's permission. The root project is MIT-licensed, but upstream code, datasets, and checkpoints retain their own terms. In particular, the referenced Wav2Lip repository states that its open-source results are limited to research, academic, and personal use; review the upstream terms before using any output commercially.
