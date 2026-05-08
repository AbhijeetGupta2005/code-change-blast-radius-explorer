# Contributing

Thanks for improving Code Change Blast-Radius Explorer. The project is intentionally dependency-light, so small, focused changes are easiest to review.

## Local Setup

Use Python 3.10 or newer.

```bash
python -m unittest discover -s tests -v
```

The browser app has no build step. Run it with:

```bash
python blast_radius_web.py --root demo_repo --port 8000
```

Then open:

```text
http://127.0.0.1:8000
```

## Good First Changes

- Add parser fixtures for JS/TS or Python import edge cases.
- Improve graph scoring explanations.
- Add UI tests around browser filtering and graph simplification.
- Add support for another language parser while keeping the dependency graph contract stable.

## Before Submitting

Run:

```bash
python -m unittest discover -s tests -v
node --check web/app.js
node --check web/analysis_view.js
node --check web/graph.js
node --check web/utils.js
```

If you change the public JSON shape, update the README and the result-contract test.
