from __future__ import annotations

import json
from html import escape
from pathlib import Path


def infer_area(path: str) -> str:
    parts = Path(path).parts
    return parts[0] if len(parts) > 1 else "(root)"


def render_html_report(result: dict[str, object], missing: list[str]) -> str:
    stats = result["graph_stats"]
    impacted = result["impacted"]
    impacted_areas = result["impacted_areas"]
    likely_tests = result["likely_tests"]
    prioritized_tests = result["prioritized_tests"]
    coupled_components = result["coupled_components"]

    def render_changed_files() -> str:
        return "".join(
            f'<span class="chip chip-change">{escape(str(file))}</span>'
            for file in result["changed_files"]
        )

    def render_stat_cards() -> str:
        cards = [
            ("Files Scanned", stats["files_scanned"], "sand"),
            ("Dependency Edges", stats["edges"], "teal"),
            ("Impacted Files", len(impacted), "ink"),
            ("Likely Tests", len(likely_tests), "rust"),
            ("Coupled Clusters", stats["strongly_coupled_clusters"], "gold"),
        ]
        return "".join(
            "<article class='stat-card'>"
            f"<p class='stat-label'>{escape(str(label))}</p>"
            f"<p class='stat-value stat-{escape(str(accent))}'>{escape(str(value))}</p>"
            "</article>"
            for label, value, accent in cards
        )

    def render_area_cards() -> str:
        if not impacted_areas:
            return "<p class='empty'>No impacted areas were detected.</p>"

        html_parts = []
        for area in impacted_areas:
            changed_text = ""
            if int(area["changed_count"]):
                changed_text = f" | {area['changed_count']} changed"
            html_parts.append(
                "<article class='area-card'>"
                f"<p class='area-name'>{escape(str(area['area']))}</p>"
                f"<p class='area-meta'>{area['file_count']} files | "
                f"{area['test_count']} tests{changed_text}</p>"
                f"<p class='area-risk'>Closest d={area['closest_distance']} | "
                f"Peak score {area['highest_risk_score']}</p>"
                "</article>"
            )
        return "".join(html_parts)

    def render_test_items() -> str:
        if not prioritized_tests:
            return "<li class='empty'>No test files were reached in the current blast radius.</li>"
        html_parts = []
        for test in prioritized_tests:
            reason_items = "".join(
                f"<li>{escape(str(reason))}</li>"
                for reason in test.get("reasons", [])
            )
            reasons = f"<ul class='reason-list'>{reason_items}</ul>" if reason_items else ""
            html_parts.append(
                "<li>"
                f"<strong>{escape(str(test['file']))}</strong>"
                f"<br><span>priority {int(test['priority_score'])} | "
                f"from {escape(str(test['source_change']))} | "
                f"distance {int(test['distance'])}</span>"
                f"{reasons}"
                "</li>"
            )
        return "".join(html_parts)

    def render_cluster_items() -> str:
        if not coupled_components:
            return "<li class='empty'>No strongly coupled clusters were detected.</li>"
        return "".join(
            "<li>" + escape(", ".join(component)) + "</li>"
            for component in coupled_components[:5]
        )

    def render_missing_callout() -> str:
        if not missing:
            return ""
        items = "".join(f"<li>{escape(item)}</li>" for item in missing)
        return (
            "<section class='callout'>"
            "<h2>Files Not Found</h2>"
            "<p>These changed paths were not present in the scanned graph.</p>"
            f"<ul>{items}</ul>"
            "</section>"
        )

    def render_impacted_rows() -> str:
        rows = []
        for item in impacted:
            badges = []
            if int(item["distance"]) == 0:
                badges.append("<span class='table-badge badge-change'>changed</span>")
            if bool(item["is_test"]):
                badges.append("<span class='table-badge badge-test'>test</span>")
            if bool(item["in_cycle"]):
                badges.append("<span class='table-badge badge-cycle'>cycle</span>")
            badges_html = "".join(badges) or (
                "<span class='table-badge badge-plain'>impacted</span>"
            )

            rows.append(
                "<tr>"
                f"<td>{escape(str(item['file']))}</td>"
                f"<td>{escape(infer_area(str(item['file'])))}</td>"
                f"<td>{item['distance']}</td>"
                f"<td>{item['risk_score']}</td>"
                f"<td>{item['dependent_count']}</td>"
                f"<td>{item['dependency_count']}</td>"
                f"<td>{badges_html}</td>"
                f"<td>{escape(' -> '.join(item['path_from_change']))}</td>"
                "</tr>"
            )
        return "".join(rows)

    report_payload = json.dumps(result, separators=(",", ":")).replace("</", "<\\/")
    template = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Blast Radius Report</title>
  <style>
    :root {
      --bg: #f6efe4;
      --bg-deep: #eedbc4;
      --panel: rgba(255, 250, 243, 0.86);
      --panel-strong: rgba(255, 248, 238, 0.96);
      --ink: #1d2934;
      --muted: #5b6874;
      --line: rgba(31, 58, 79, 0.14);
      --teal: #1e6f6d;
      --teal-soft: #d7eeeb;
      --rust: #c95b33;
      --rust-soft: #f5ddd2;
      --gold: #b8860b;
      --gold-soft: #f0e3b0;
      --sand: #7f6844;
      --sand-soft: #efe2c6;
      --shadow: 0 18px 40px rgba(35, 45, 59, 0.12);
    }

    * {
      box-sizing: border-box;
    }

    body {
      margin: 0;
      font-family: "Aptos", "Trebuchet MS", "Gill Sans", sans-serif;
      color: var(--ink);
      background:
        radial-gradient(circle at top left, rgba(32, 111, 109, 0.18), transparent 28%),
        radial-gradient(circle at top right, rgba(201, 91, 51, 0.16), transparent 24%),
        linear-gradient(180deg, #fbf6ef 0%, var(--bg) 44%, var(--bg-deep) 100%);
      min-height: 100vh;
    }

    .shell {
      width: min(1180px, calc(100% - 32px));
      margin: 0 auto;
      padding: 32px 0 48px;
    }

    .hero {
      position: relative;
      overflow: hidden;
      background: linear-gradient(135deg, rgba(255, 252, 247, 0.94), rgba(248, 238, 224, 0.9));
      border: 1px solid rgba(31, 58, 79, 0.08);
      border-radius: 28px;
      box-shadow: var(--shadow);
      padding: 28px;
      margin-bottom: 24px;
    }

    .hero::after {
      content: "";
      position: absolute;
      inset: auto -80px -100px auto;
      width: 240px;
      height: 240px;
      background: radial-gradient(circle, rgba(30, 111, 109, 0.16), transparent 64%);
      pointer-events: none;
    }

    .eyebrow {
      margin: 0 0 10px;
      text-transform: uppercase;
      letter-spacing: 0.12em;
      font-size: 0.76rem;
      color: var(--teal);
      font-weight: 700;
    }

    h1, h2, h3 {
      font-family: "Georgia", "Palatino Linotype", serif;
      letter-spacing: -0.02em;
      margin: 0;
    }

    h1 {
      font-size: clamp(2rem, 4vw, 3.3rem);
      line-height: 1.02;
      max-width: 11ch;
    }

    .hero-copy {
      max-width: 760px;
    }

    .hero-copy p {
      margin: 14px 0 0;
      color: var(--muted);
      font-size: 1.02rem;
      line-height: 1.6;
    }

    .chips {
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      margin-top: 18px;
    }

    .chip {
      display: inline-flex;
      align-items: center;
      padding: 9px 14px;
      border-radius: 999px;
      font-size: 0.92rem;
      border: 1px solid transparent;
      backdrop-filter: blur(10px);
    }

    .chip-change {
      background: rgba(201, 91, 51, 0.12);
      color: #8d3b1c;
      border-color: rgba(201, 91, 51, 0.18);
    }

    .hero-meta {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
      gap: 12px;
      margin-top: 22px;
    }

    .meta-card,
    .stat-card,
    .area-card,
    .panel,
    .callout {
      background: var(--panel);
      border: 1px solid rgba(31, 58, 79, 0.08);
      box-shadow: var(--shadow);
    }

    .meta-card {
      padding: 16px 18px;
      border-radius: 20px;
    }

    .meta-label {
      margin: 0;
      color: var(--muted);
      font-size: 0.84rem;
      text-transform: uppercase;
      letter-spacing: 0.08em;
    }

    .meta-value {
      margin: 8px 0 0;
      font-size: 1.1rem;
      font-weight: 700;
    }

    .stats {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
      gap: 14px;
      margin-bottom: 24px;
    }

    .stat-card {
      border-radius: 22px;
      padding: 18px 18px 20px;
    }

    .stat-label {
      margin: 0;
      color: var(--muted);
      font-size: 0.88rem;
      text-transform: uppercase;
      letter-spacing: 0.08em;
    }

    .stat-value {
      margin: 10px 0 0;
      font-size: clamp(1.8rem, 3vw, 2.5rem);
      font-weight: 700;
    }

    .stat-sand { color: var(--sand); }
    .stat-teal { color: var(--teal); }
    .stat-ink { color: var(--ink); }
    .stat-rust { color: var(--rust); }
    .stat-gold { color: var(--gold); }

    .grid {
      display: grid;
      grid-template-columns: 1.1fr 0.9fr;
      gap: 18px;
      margin-bottom: 24px;
    }

    .stack {
      display: grid;
      gap: 18px;
    }

    .panel {
      border-radius: 26px;
      padding: 22px;
      overflow: hidden;
    }

    .panel p,
    .panel li,
    .callout p,
    .callout li {
      color: var(--muted);
      line-height: 1.55;
    }

    .panel-header {
      display: flex;
      align-items: baseline;
      justify-content: space-between;
      gap: 12px;
      margin-bottom: 18px;
    }

    .panel-header p {
      margin: 0;
      font-size: 0.95rem;
    }

    .area-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
      gap: 12px;
    }

    .area-card {
      border-radius: 20px;
      padding: 16px;
      background: var(--panel-strong);
    }

    .area-name,
    .area-meta,
    .area-risk {
      margin: 0;
    }

    .area-name {
      font-size: 1.03rem;
      font-weight: 700;
      color: var(--ink);
    }

    .area-meta {
      margin-top: 8px;
      color: var(--muted);
      font-size: 0.94rem;
    }

    .area-risk {
      margin-top: 10px;
      color: var(--teal);
      font-size: 0.9rem;
      font-weight: 700;
    }

    .list-clean {
      list-style: none;
      padding: 0;
      margin: 0;
      display: grid;
      gap: 10px;
    }

    .list-clean li {
      background: rgba(255, 255, 255, 0.5);
      border: 1px solid rgba(31, 58, 79, 0.07);
      border-radius: 16px;
      padding: 12px 14px;
    }

    .reason-list {
      margin: 8px 0 0;
      padding-left: 18px;
    }

    .reason-list li {
      margin-top: 4px;
      padding: 0;
      border: 0;
      background: transparent;
      color: var(--muted);
    }

    .callout {
      border-radius: 24px;
      padding: 20px 22px;
      margin-bottom: 24px;
      background: linear-gradient(135deg, rgba(255, 248, 231, 0.95), rgba(244, 227, 176, 0.88));
    }

    .callout h2 {
      margin-bottom: 8px;
    }

    .graph-layout {
      display: grid;
      grid-template-columns: 1.55fr 0.75fr;
      gap: 18px;
      align-items: start;
    }

    .graph-stage {
      border-radius: 22px;
      background: linear-gradient(180deg, rgba(255, 252, 247, 0.92), rgba(242, 232, 219, 0.88));
      border: 1px solid rgba(31, 58, 79, 0.08);
      min-height: 440px;
      overflow: auto;
      padding: 12px;
    }

    #impact-graph {
      width: 100%;
      min-height: 420px;
      display: block;
    }

    .graph-legend {
      display: flex;
      flex-wrap: wrap;
      gap: 10px 14px;
      margin-top: 14px;
      color: var(--muted);
      font-size: 0.9rem;
    }

    .legend-dot {
      width: 12px;
      height: 12px;
      border-radius: 999px;
      display: inline-block;
      margin-right: 8px;
      vertical-align: middle;
    }

    .dot-changed { background: var(--rust); }
    .dot-impacted { background: var(--teal); }
    .dot-test { background: var(--gold); }
    .dot-cycle { background: var(--sand); }

    .detail-card {
      border-radius: 22px;
      padding: 18px;
      background: rgba(255, 252, 247, 0.9);
      border: 1px solid rgba(31, 58, 79, 0.08);
    }

    .detail-card h3 {
      font-size: 1.2rem;
      margin-bottom: 6px;
      word-break: break-word;
    }

    .detail-meta {
      margin: 0 0 14px;
      color: var(--teal);
      font-weight: 700;
    }

    .detail-grid {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 10px;
      margin: 16px 0;
    }

    .detail-metric {
      background: rgba(30, 111, 109, 0.07);
      border-radius: 16px;
      padding: 12px;
    }

    .detail-metric p {
      margin: 0;
    }

    .detail-metric .label {
      font-size: 0.8rem;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      color: var(--muted);
    }

    .detail-metric .value {
      margin-top: 8px;
      font-size: 1.1rem;
      font-weight: 700;
      color: var(--ink);
    }

    .detail-path {
      margin-top: 16px;
      padding-top: 16px;
      border-top: 1px solid var(--line);
    }

    .detail-path code {
      display: block;
      margin-top: 8px;
      padding: 12px 14px;
      border-radius: 16px;
      background: rgba(29, 41, 52, 0.06);
      color: var(--ink);
      white-space: pre-wrap;
      word-break: break-word;
      font-family: "Consolas", "SFMono-Regular", monospace;
      font-size: 0.9rem;
    }

    .table-wrap {
      overflow: auto;
      border-radius: 22px;
      background: rgba(255, 252, 247, 0.84);
      border: 1px solid rgba(31, 58, 79, 0.08);
    }

    table {
      width: 100%;
      border-collapse: collapse;
      min-width: 900px;
    }

    th,
    td {
      text-align: left;
      padding: 14px 16px;
      border-bottom: 1px solid rgba(31, 58, 79, 0.08);
      vertical-align: top;
    }

    th {
      font-size: 0.82rem;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      color: var(--muted);
      background: rgba(248, 238, 224, 0.7);
      position: sticky;
      top: 0;
      z-index: 1;
    }

    td {
      font-size: 0.95rem;
      line-height: 1.45;
    }

    .table-badge {
      display: inline-flex;
      padding: 5px 10px;
      border-radius: 999px;
      font-size: 0.8rem;
      font-weight: 700;
      margin-right: 6px;
      margin-bottom: 6px;
    }

    .badge-change { background: rgba(201, 91, 51, 0.14); color: #8d3b1c; }
    .badge-test { background: rgba(184, 134, 11, 0.16); color: #8a6400; }
    .badge-cycle { background: rgba(127, 104, 68, 0.15); color: #6d542e; }
    .badge-plain { background: rgba(30, 111, 109, 0.11); color: var(--teal); }

    .empty {
      margin: 0;
      color: var(--muted);
    }

    .graph-edge {
      fill: none;
      stroke: rgba(31, 58, 79, 0.22);
      stroke-width: 2.4;
    }

    .graph-layer-label {
      font-size: 16px;
      font-weight: 700;
      fill: var(--ink);
      font-family: "Aptos", "Trebuchet MS", "Gill Sans", sans-serif;
    }

    .graph-layer-count {
      font-size: 12px;
      fill: var(--muted);
      font-family: "Aptos", "Trebuchet MS", "Gill Sans", sans-serif;
    }

    .node rect {
      rx: 16;
      ry: 16;
      stroke: rgba(29, 41, 52, 0.14);
      stroke-width: 1.2;
      filter: drop-shadow(0 10px 16px rgba(35, 45, 59, 0.12));
    }

    .node text {
      font-family: "Aptos", "Trebuchet MS", "Gill Sans", sans-serif;
      pointer-events: none;
    }

    .node-title {
      fill: var(--ink);
      font-size: 14px;
      font-weight: 700;
    }

    .node-meta {
      fill: var(--muted);
      font-size: 11px;
    }

    .node-changed rect { fill: rgba(201, 91, 51, 0.16); }
    .node-impacted rect { fill: rgba(30, 111, 109, 0.12); }
    .node-test rect { fill: rgba(184, 134, 11, 0.18); }
    .node-cycle rect { fill: rgba(127, 104, 68, 0.18); }

    .node:focus rect,
    .node:hover rect {
      stroke: rgba(29, 41, 52, 0.36);
      stroke-width: 1.6;
    }

    @media (max-width: 980px) {
      .grid,
      .graph-layout {
        grid-template-columns: 1fr;
      }

      .shell {
        width: min(100% - 20px, 1180px);
      }
    }
  </style>
</head>
<body>
  <main class="shell">
    <section class="hero">
      <p class="eyebrow">Code Change Blast-Radius Explorer</p>
      <div class="hero-copy">
        <h1>Dependency impact you can explain.</h1>
        <p>This report turns a set of changed files into an impact map, area summary, and shortest-path explanation so you can decide what to review, retest, and watch more carefully.</p>
      </div>
      <div class="chips">__CHANGED_FILES__</div>
      <div class="hero-meta">
        <article class="meta-card">
          <p class="meta-label">Root Folder</p>
          <p class="meta-value">__ROOT__</p>
        </article>
        <article class="meta-card">
          <p class="meta-label">Largest Cluster</p>
          <p class="meta-value">__LARGEST_CLUSTER__ files</p>
        </article>
        <article class="meta-card">
          <p class="meta-label">Impacted Areas</p>
          <p class="meta-value">__AREA_COUNT__ areas</p>
        </article>
      </div>
    </section>

    <section class="stats">__STAT_CARDS__</section>
    __MISSING_CALLOUT__

    <section class="grid">
      <article class="panel">
        <div class="panel-header">
          <h2>Impacted Areas</h2>
          <p>Grouped by top-level folder so the output stays decision-friendly.</p>
        </div>
        <div class="area-grid">__AREA_CARDS__</div>
      </article>

      <div class="stack">
        <article class="panel">
          <div class="panel-header">
            <h2>Likely Tests To Rerun</h2>
            <p>Files reached through reverse dependency traversal.</p>
          </div>
          <ul class="list-clean">__TEST_ITEMS__</ul>
        </article>
        <article class="panel">
          <div class="panel-header">
            <h2>Coupled Clusters</h2>
            <p>Strongly connected components often amplify blast radius risk.</p>
          </div>
          <ul class="list-clean">__CLUSTER_ITEMS__</ul>
        </article>
      </div>
    </section>

    <section class="panel">
      <div class="panel-header">
        <h2>Impact Graph</h2>
        <p>Columns represent propagation distance from the changed files.</p>
      </div>
      <div class="graph-layout">
        <div>
          <div class="graph-stage">
            <svg id="impact-graph" role="img" aria-label="Impact graph"></svg>
          </div>
          <div class="graph-legend">
            <span><span class="legend-dot dot-changed"></span>changed file</span>
            <span><span class="legend-dot dot-impacted"></span>impacted file</span>
            <span><span class="legend-dot dot-test"></span>likely test</span>
            <span><span class="legend-dot dot-cycle"></span>cycle member</span>
          </div>
        </div>

        <aside class="detail-card">
          <h3 id="detail-title">Select a node</h3>
          <p class="detail-meta" id="detail-meta">Hover a file card in the graph to inspect it.</p>
          <div class="detail-grid">
            <div class="detail-metric">
              <p class="label">Risk Score</p>
              <p class="value" id="detail-risk">-</p>
            </div>
            <div class="detail-metric">
              <p class="label">Distance</p>
              <p class="value" id="detail-distance">-</p>
            </div>
            <div class="detail-metric">
              <p class="label">Dependents</p>
              <p class="value" id="detail-dependents">-</p>
            </div>
            <div class="detail-metric">
              <p class="label">Dependencies</p>
              <p class="value" id="detail-dependencies">-</p>
            </div>
          </div>
          <div class="detail-path">
            <p class="label">Shortest Propagation Path</p>
            <code id="detail-path">-</code>
          </div>
        </aside>
      </div>
    </section>

    <section class="panel">
      <div class="panel-header">
        <h2>Impacted Files</h2>
        <p>Detailed breakdown of every reached file in the current blast radius.</p>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>File</th>
              <th>Area</th>
              <th>Distance</th>
              <th>Risk</th>
              <th>Dependents</th>
              <th>Deps</th>
              <th>Kind</th>
              <th>Shortest Path</th>
            </tr>
          </thead>
          <tbody>__TABLE_ROWS__</tbody>
        </table>
      </div>
    </section>
  </main>

  <script id="report-data" type="application/json">__REPORT_DATA__</script>
  <script>
    const data = JSON.parse(document.getElementById("report-data").textContent);
    const graph = data.impact_graph;
    const svg = document.getElementById("impact-graph");
    const detailTitle = document.getElementById("detail-title");
    const detailMeta = document.getElementById("detail-meta");
    const detailRisk = document.getElementById("detail-risk");
    const detailDistance = document.getElementById("detail-distance");
    const detailDependents = document.getElementById("detail-dependents");
    const detailDependencies = document.getElementById("detail-dependencies");
    const detailPath = document.getElementById("detail-path");

    function setDetail(node) {
      const labelMap = {
        changed: "Changed file",
        impacted: "Impacted file",
        test: "Likely test",
        cycle: "Cycle member"
      };

      detailTitle.textContent = node.file;
      detailMeta.textContent =
        `${labelMap[node.kind] || "Impacted file"} | area ${node.area} | from ${node.source_change}`;
      detailRisk.textContent = String(node.risk_score);
      detailDistance.textContent = String(node.distance);
      detailDependents.textContent = String(node.dependent_count);
      detailDependencies.textContent = String(node.dependency_count);
      detailPath.textContent = node.path_from_change.join(" -> ");
    }

    function buildGraph() {
      if (!graph.nodes.length) {
        const empty = document.createElementNS("http://www.w3.org/2000/svg", "text");
        empty.setAttribute("x", "40");
        empty.setAttribute("y", "56");
        empty.setAttribute("fill", "#5b6874");
        empty.setAttribute("font-size", "16");
        empty.textContent = "No impacted files were found.";
        svg.appendChild(empty);
        return;
      }

      const groups = new Map();
      for (const node of graph.nodes) {
        const bucket = groups.get(node.distance) || [];
        bucket.push(node);
        groups.set(node.distance, bucket);
      }

      const layers = Array.from(groups.keys()).sort((a, b) => a - b);
      for (const layer of layers) {
        groups.get(layer).sort((a, b) => {
          if (b.risk_score !== a.risk_score) {
            return b.risk_score - a.risk_score;
          }
          return a.file.localeCompare(b.file);
        });
      }

      const nodeWidth = 212;
      const nodeHeight = 56;
      const gapX = 252;
      const gapY = 86;
      const padX = 70;
      const padY = 96;
      const maxRows = Math.max(...layers.map((layer) => groups.get(layer).length), 1);
      const width = Math.max(980, padX * 2 + Math.max(layers.length - 1, 0) * gapX + nodeWidth + 120);
      const height = Math.max(420, padY * 2 + Math.max(maxRows - 1, 0) * gapY);

      svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
      svg.innerHTML = "";

      const positions = new Map();

      for (let layerIndex = 0; layerIndex < layers.length; layerIndex += 1) {
        const layer = layers[layerIndex];
        const nodes = groups.get(layer);
        const x = padX + layerIndex * gapX;
        const contentHeight = nodes.length === 1 ? nodeHeight : ((nodes.length - 1) * gapY + nodeHeight);
        const startY = Math.max(88, (height - contentHeight) / 2);

        const heading = document.createElementNS("http://www.w3.org/2000/svg", "text");
        heading.setAttribute("x", String(x));
        heading.setAttribute("y", "42");
        heading.setAttribute("class", "graph-layer-label");
        heading.textContent = `Distance ${layer}`;
        svg.appendChild(heading);

        const sub = document.createElementNS("http://www.w3.org/2000/svg", "text");
        sub.setAttribute("x", String(x));
        sub.setAttribute("y", "62");
        sub.setAttribute("class", "graph-layer-count");
        sub.textContent = `${nodes.length} file${nodes.length === 1 ? "" : "s"}`;
        svg.appendChild(sub);

        nodes.forEach((node, rowIndex) => {
          positions.set(node.file, {
            x,
            y: startY + rowIndex * gapY,
            width: nodeWidth,
            height: nodeHeight,
            node
          });
        });
      }

      for (const edge of graph.edges) {
        const source = positions.get(edge.source);
        const target = positions.get(edge.target);
        if (!source || !target) {
          continue;
        }

        const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
        const startX = source.x + source.width;
        const startY = source.y + source.height / 2;
        const endX = target.x;
        const endY = target.y + target.height / 2;
        const curve = Math.max(36, (endX - startX) / 2);
        path.setAttribute(
          "d",
          `M ${startX} ${startY} C ${startX + curve} ${startY}, ${endX - curve} ${endY}, ${endX} ${endY}`
        );
        path.setAttribute("class", "graph-edge");
        svg.appendChild(path);
      }

      for (const entry of positions.values()) {
        const nodeGroup = document.createElementNS("http://www.w3.org/2000/svg", "g");
        nodeGroup.setAttribute("class", `node node-${entry.node.kind}`);
        nodeGroup.setAttribute("tabindex", "0");

        const rect = document.createElementNS("http://www.w3.org/2000/svg", "rect");
        rect.setAttribute("x", String(entry.x));
        rect.setAttribute("y", String(entry.y));
        rect.setAttribute("width", String(entry.width));
        rect.setAttribute("height", String(entry.height));
        nodeGroup.appendChild(rect);

        const title = document.createElementNS("http://www.w3.org/2000/svg", "text");
        title.setAttribute("x", String(entry.x + 14));
        title.setAttribute("y", String(entry.y + 24));
        title.setAttribute("class", "node-title");
        title.textContent = entry.node.file.length > 28
          ? `${entry.node.file.slice(0, 27)}...`
          : entry.node.file;
        nodeGroup.appendChild(title);

        const meta = document.createElementNS("http://www.w3.org/2000/svg", "text");
        meta.setAttribute("x", String(entry.x + 14));
        meta.setAttribute("y", String(entry.y + 43));
        meta.setAttribute("class", "node-meta");
        meta.textContent = `score ${entry.node.risk_score} | ${entry.node.area}`;
        nodeGroup.appendChild(meta);

        const hint = document.createElementNS("http://www.w3.org/2000/svg", "title");
        hint.textContent = `${entry.node.file}\n${entry.node.path_from_change.join(" -> ")}`;
        nodeGroup.appendChild(hint);

        nodeGroup.addEventListener("mouseenter", () => setDetail(entry.node));
        nodeGroup.addEventListener("focus", () => setDetail(entry.node));

        svg.appendChild(nodeGroup);
      }

      setDetail(graph.nodes[0]);
    }

    buildGraph();
  </script>
</body>
</html>
"""
    return (
        template.replace("__CHANGED_FILES__", render_changed_files())
        .replace("__ROOT__", escape(str(result["root"])))
        .replace("__LARGEST_CLUSTER__", escape(str(stats["largest_cluster"])))
        .replace("__AREA_COUNT__", escape(str(len(impacted_areas))))
        .replace("__STAT_CARDS__", render_stat_cards())
        .replace("__MISSING_CALLOUT__", render_missing_callout())
        .replace("__AREA_CARDS__", render_area_cards())
        .replace("__TEST_ITEMS__", render_test_items())
        .replace("__CLUSTER_ITEMS__", render_cluster_items())
        .replace("__TABLE_ROWS__", render_impacted_rows())
        .replace("__REPORT_DATA__", report_payload)
    )


def write_html_report(output_path: Path, result: dict[str, object], missing: list[str]) -> Path:
    output_path = output_path.resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(render_html_report(result, missing), encoding="utf-8")
    return output_path


