# Demo artifact checklist

This directory intentionally contains no generated media yet. Add a demo only after running the pinned pipeline with voice and likeness inputs whose subjects consented to this use.

A portfolio-ready demo should include:

- `result.mp4` — the final Wav2Lip output from `artifacts/<run-id>/result.mp4`;
- `thumbnail.jpg` — a representative frame from the result;
- `speech.wav` — optional Tortoise output when the speaker approved redistribution; and
- `manifest.json` — the run manifest, reviewed to ensure local paths reveal no private information.

Suggested generation command after model setup:

```bash
python runner.py \
  --text-file inputs/script.txt \
  --face-video inputs/face.mp4 \
  --reference-audio inputs/reference-1.wav
```

Copy only reviewed, redistributable artifacts into this directory. Do not commit private source media, model checkpoints, or unreviewed voice recordings.
