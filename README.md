# Code Change Blast-Radius Explorer

Code Change Blast-Radius Explorer predicts which files and tests are likely to be affected when a source file changes. It is a DSA-heavy developer tool built around dependency graphs, reverse traversal, shortest paths, strongly connected components, and test prioritization.

It turns core DSA ideas into a practical developer tool:

- model a codebase as a directed dependency graph
- reverse the graph to find dependents
- run multi-source BFS from changed files
- surface shortest impact paths for explainability
- detect strongly connected components to flag tightly coupled modules
- summarize impact by architectural area
- export a self-contained HTML report for demos and reviews

## Quick Start

No external Python packages are required.

```bash
python blast_radius.py --root demo_repo --changed db/store.py --show-paths
```

Run the browser app:

```bash
python blast_radius_web.py --root demo_repo --port 8000
```

Then open:

```text
http://127.0.0.1:8000
```

For a portfolio walkthrough, use [DEMO.md](DEMO.md).

## Why this stands out as a DSA project

This is much stronger than a generic sorting visualizer because it solves a real software engineering problem while still making the algorithms easy to explain.

Core concepts used:

- graph construction
- reverse adjacency lists
- breadth-first search
- strongly connected components
- heuristic risk ranking

## What the current version does

- scans Python, JavaScript, and TypeScript source trees
- uses Python AST parsing for more accurate import resolution
- uses a token-aware JS/TS import scanner that handles multiline imports, `import type`, `export ... from`, dynamic `import()`, `require()`, `require.resolve()`, and import attributes
- supports relative Python imports such as `from . import helpers` and `from ..pkg import module`
- builds dependency and reverse-dependency graphs
- estimates direct and transitive impact from one or more changed files
- shows likely tests to rerun
- ranks likely tests by priority instead of only listing them
- shows one shortest propagation path to each impacted file
- highlights strongly coupled clusters that may amplify change risk
- groups impacted files by top-level area such as `app`, `services`, or `tests`
- emits structured impact-graph data in JSON output
- can generate a polished standalone HTML report with a visual impact graph
- includes a zero-dependency local browser app for interactive analysis
- skips heavyweight generated folders such as `node_modules`, `.git`, `dist`, and `__pycache__`
- caches project graphs in-process so repeated browser analyses are faster
- reuses unchanged file dependency parses between rescans with an incremental dependency cache
- supports file-level and area-level graph views in the browser app
- lets you filter the visible blast radius by area, search text, and test visibility
- can simplify very large file graphs by collapsing lower-priority nodes
- remembers the last root, selected files, graph filters, and distance limit in the browser
- shows explainable reasons for prioritized test ranking

## Project structure

```text
.
|-- CONTRIBUTING.md
|-- DEMO.md
|-- LICENSE
|-- README.md
|-- blast_radius.py
|-- blast_radius_core
|   |-- analysis.py
|   |-- cli.py
|   |-- js_ts_parser.py
|   |-- project.py
|   |-- python_parser.py
|   |-- runner.py
|   |-- scan.py
|   `-- utils.py
|-- blast_radius_report.py
|-- blast_radius_web.py
|-- demo_repo
|   |-- app
|   |   |-- main.py
|   |   `-- routes.py
|   |-- db
|   |   `-- store.py
|   |-- services
|   |   |-- auth.py
|   |   `-- user.py
|   `-- tests
|       |-- test_auth.py
|       `-- test_user.py
|-- web
|   |-- analysis_view.js
|   |-- app.js
|   |-- graph.js
|   |-- index.html
|   |-- styles.css
|   `-- utils.js
|-- pyproject.toml
`-- tests
    |-- test_blast_radius.py
    |-- test_blast_radius_web.py
    `-- fixtures
```

## How it works

1. Scan source files under a root folder.
2. Extract local imports and resolve them to files.
3. Build:
   - a dependency graph: `file -> imported local files`
   - a reverse graph: `file -> files that depend on it`
4. Run BFS on the reverse graph from the changed files.
5. Rank impacted files using distance, fan-in, fan-out, and cycle membership.
6. Detect strongly connected components to identify tightly coupled clusters.

## Run it

Analyze the demo repo:

```bash
python blast_radius.py --root demo_repo --changed services/auth.py
```

Show shortest impact paths:

```bash
python blast_radius.py --root demo_repo --changed db/store.py --show-paths
```

Generate a visual report:

```bash
python blast_radius.py --root demo_repo --changed db/store.py --show-paths --html-report demo_report.html
```

Limit propagation depth:

```bash
python blast_radius.py --root demo_repo --changed db/store.py --max-distance 1
```

Get machine-readable output:

```bash
python blast_radius.py --root demo_repo --changed services/auth.py --json
```

## Browser app

Run the local browser app:

```bash
python blast_radius_web.py --root demo_repo --port 8000
```

Then open:

```text
http://127.0.0.1:8000
```

The browser app lets you:

- scan a codebase and browse source files
- click files to mark them as changed
- run the analysis without typing CLI commands
- inspect impacted areas, likely tests, and the graph visually
- inspect prioritized tests with source-change context
- download the raw JSON analysis for automation or debugging
- download the HTML report straight from the UI
- rerun analyses quickly against the same root thanks to the shared project cache
- switch between file graph and area graph views
- filter results by area, search query, or by hiding tests
- simplify large file graphs so lower-priority nodes collapse into summary nodes
- reopen the app with your last root, selected files, and result filters restored
- expand prioritized tests to see why each one was ranked highly

## Example insight

For a change in `db/store.py`, the tool now correctly identifies:

- direct impact on `services/auth.py` and `services/user.py`
- transitive impact on `app/routes.py`, `app/main.py`, and related tests
- the shortest explanation path for each impacted file
- the architectural areas most affected, not just the raw file list

That means the output is not just "what changed might affect what", but also "why".

## Report output

The HTML report includes:

- summary cards for scale and risk
- impacted-area grouping
- prioritized tests to rerun
- a layered impact graph by propagation distance
- a detailed table with shortest-path explanations

This makes the project much easier to demo in an interview or portfolio walkthrough.

## Performance notes

The current version is tuned for real repos, not just the tiny demo:

- scans prune common heavy directories like `node_modules`, `.git`, `dist`, `build`, and `__pycache__`
- the browser app reuses a cached project graph when the scanned files have not changed
- unchanged files reuse cached dependency parse results after rescans
- browser search and result filters are debounced so larger result sets feel smoother
- the file picker only renders the first chunk of large match sets, which keeps the UI responsive on bigger codebases
- the graph view can collapse impacted files into area-level nodes, which makes larger blast radii much easier to read
- the simplified file graph preserves changed files, tests, cycles, and highest-risk files first

## Run tests

```bash
python -m unittest discover -s tests -v
```

Optional JavaScript syntax checks:

```bash
node --check web/app.js
node --check web/analysis_view.js
node --check web/graph.js
node --check web/utils.js
```

The tests cover:

- demo-repo impact propagation
- relative Python import resolution
- realistic JS/TS import parsing scenarios
- JS/TS edge cases such as barrel imports, import attributes, dynamic import options, and `require.resolve()`
- prioritized test scoring
- propagation depth limiting
- strongly connected component detection
- area summary generation
- HTML report rendering and writing
- stable result payload keys for downstream integrations
- browser app scan, analyze, and report endpoints
- ignored-directory pruning
- cache refresh when source files change
- incremental file dependency cache reuse
- browser static module serving

## Portfolio pitch

"I built a blast-radius explorer that models a codebase as a dependency graph. When a file changes, it traverses the reverse graph with BFS to estimate the affected files and tests. I also added shortest-path explanations and strongly connected component detection to highlight tightly coupled areas of the system."

## GitHub Publishing Checklist

- Replace `your-username` in [pyproject.toml](pyproject.toml) with your GitHub username.
- Add screenshots or a short screen recording of the browser app.
- Initialize Git if needed, commit the project, and push it to GitHub.
- Use the demo flow in [DEMO.md](DEMO.md) for the repository description or project presentation.

## Strong next upgrades

- compare predicted blast radius against real changed files from commit history
- add package-level and service-level summaries for large repos
- add package-level filters and ownership-aware test ranking

## Current limits

- JS/TS support is scanner-based rather than a full compiler AST, so very exotic syntax can still need new test cases.
- Test priority is graph-based; it does not yet use historical failures, runtime duration, or code ownership.
