# Contributing to Vaulty File Decoder

Contributions are welcome!

## Development Setup

```bash
git clone <repo-url>
cd vdecoder
python3 -m unittest discover -s tests -v
```

## Guidelines

- Keep the core decoder free of mandatory third-party dependencies.
- Add unit tests in `tests/` for any new signature, container format, or decoding strategy.
- Never commit personal media files, real file paths, or test fixtures derived from private data.
