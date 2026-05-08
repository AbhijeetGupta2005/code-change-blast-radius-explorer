# Demo Guide

This walkthrough is designed for a portfolio demo or interview explanation.

## 1. Start With The Problem

When a shared file changes, engineers need to know what else might break. This project models a codebase as a dependency graph and walks the reverse graph to estimate the blast radius.

## 2. Run The CLI Demo

```bash
python blast_radius.py --root demo_repo --changed db/store.py --show-paths
```

Expected story:

- `db/store.py` is the changed file.
- `services/auth.py` and `services/user.py` are directly impacted.
- `app/main.py`, `app/routes.py`, and both test files are transitively impacted.
- The output explains shortest paths such as `db/store.py -> services/auth.py -> tests/test_auth.py`.

## 3. Show JSON Output

```bash
python blast_radius.py --root demo_repo --changed db/store.py --max-distance 2 --json
```

Point out:

- `prioritized_tests` ranks tests with explainable reasons.
- `impact_graph` gives file-level graph data.
- `area_impact_graph` gives architecture-level graph data.

## 4. Show The Browser App

```bash
python blast_radius_web.py --root demo_repo --port 8000
```

Open:

```text
http://127.0.0.1:8000
```

Demo flow:

1. Select `db/store.py`.
2. Click `Analyze Blast Radius`.
3. Switch between file graph and area graph.
4. Expand a prioritized test to show why it was selected.
5. Toggle `Simplify graph` to explain the large-repo mode.
6. Download the JSON or HTML report.

## 5. Explain The DSA

- Directed graph: each file points to the files it imports.
- Reverse graph: each file points to files that depend on it.
- Multi-source BFS: starts from all changed files and finds affected dependents.
- Strongly connected components: detects tightly coupled cycles.
- Heuristic ranking: combines graph distance, fan-in, fan-out, and cycle membership.

## 6. Honest Limitations

- JS/TS parsing is scanner-based rather than a full compiler AST.
- Test priority is graph-based and does not yet use historical failures or runtime duration.
- The tool estimates likely impact; it does not replace running tests.
