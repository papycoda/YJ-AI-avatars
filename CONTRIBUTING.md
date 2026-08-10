# Contributing

## API development

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
ruff check .
pytest
python scripts/validate_notebooks.py
```

Use `.venv\Scripts\Activate.ps1` on Windows PowerShell.

## Model integration

Initialize the pinned external repositories with `bash scripts/bootstrap_models.sh`. Keep model checkpoints, reference audio, source media, and generated artifacts out of commits unless they are explicitly licensed and consented portfolio examples.

Model-stage changes must retain `--dry-run` coverage and update `models.lock.json` when a source revision or checkpoint path changes.

## Pull requests

Keep API/backend changes, model-runtime changes, and generated demo assets reviewable. State which checks ran and clearly separate software verification from GPU inference or qualitative media review.
