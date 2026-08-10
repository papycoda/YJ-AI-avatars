# Security and responsible use

## Reporting a vulnerability

Please report security issues privately to the repository owner rather than opening a public issue with exploit details or sensitive media.

## Media handling

- Use voice recordings and likenesses only with the subject's permission.
- Do not commit private source media, reference recordings, model checkpoints, or unreviewed pipeline artifacts.
- Review a run manifest before publishing it because stage commands can contain local input paths.
- Treat generated talking-face media as synthetic and disclose that fact where viewers could mistake it for a real recording.

## API controls

The picture API validates safe filenames, enforces a configurable upload-size limit, checks declared MIME type, verifies image bytes with Pillow, and restricts CORS origins through configuration.

The API does not provide user authentication or authorization. Do not expose it to an untrusted network without adding an identity and access-control layer, TLS, rate limiting, and operational logging appropriate to the deployment.

## Model and dependency terms

The repository's MIT license does not override upstream code, dataset, or checkpoint terms. Review each dependency before redistributing or commercially using generated outputs. The referenced open-source Wav2Lip model explicitly carries upstream use restrictions.
