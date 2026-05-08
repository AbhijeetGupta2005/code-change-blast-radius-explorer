import { truncateLabel } from "./utils.js"

export function renderImpactGraph(els, graph, graphMode) {
  els.graph.innerHTML = ""

  const isAreaGraph = graphMode === "areas"

  if (!graph.nodes.length) {
    const empty = document.createElementNS("http://www.w3.org/2000/svg", "text")
    empty.setAttribute("x", "40")
    empty.setAttribute("y", "56")
    empty.setAttribute("fill", "#62707b")
    empty.setAttribute("font-size", "16")
    empty.textContent = "No impacted files were found."
    els.graph.appendChild(empty)
    setGraphDetail(els, null)
    return
  }

  const groups = new Map()
  for (const node of graph.nodes) {
    const bucket = groups.get(node.distance) || []
    bucket.push(node)
    groups.set(node.distance, bucket)
  }

  const layers = Array.from(groups.keys()).sort((left, right) => left - right)
  for (const layer of layers) {
    groups.get(layer).sort((left, right) => {
      if (right.risk_score !== left.risk_score) {
        return right.risk_score - left.risk_score
      }
      return getGraphNodeKey(left).localeCompare(getGraphNodeKey(right))
    })
  }

  const nodeWidth = 212
  const nodeHeight = 56
  const gapX = 252
  const gapY = 86
  const padX = 70
  const padY = 96
  const maxRows = Math.max(...layers.map((layer) => groups.get(layer).length), 1)
  const width = Math.max(980, padX * 2 + Math.max(layers.length - 1, 0) * gapX + nodeWidth + 120)
  const height = Math.max(420, padY * 2 + Math.max(maxRows - 1, 0) * gapY)

  els.graph.setAttribute("viewBox", `0 0 ${width} ${height}`)

  const positions = new Map()

  for (let layerIndex = 0; layerIndex < layers.length; layerIndex += 1) {
    const layer = layers[layerIndex]
    const nodes = groups.get(layer)
    const x = padX + layerIndex * gapX
    const contentHeight = nodes.length === 1 ? nodeHeight : ((nodes.length - 1) * gapY + nodeHeight)
    const startY = Math.max(88, (height - contentHeight) / 2)

    const heading = document.createElementNS("http://www.w3.org/2000/svg", "text")
    heading.setAttribute("x", String(x))
    heading.setAttribute("y", "42")
    heading.setAttribute("class", "graph-layer-label")
    heading.textContent = `Distance ${layer}`
    els.graph.appendChild(heading)

    const sub = document.createElementNS("http://www.w3.org/2000/svg", "text")
    sub.setAttribute("x", String(x))
    sub.setAttribute("y", "62")
    sub.setAttribute("class", "graph-layer-count")
    sub.textContent = `${nodes.length} ${isAreaGraph ? "area" : "file"}${nodes.length === 1 ? "" : "s"}`
    els.graph.appendChild(sub)

    nodes.forEach((node, rowIndex) => {
      positions.set(getGraphNodeKey(node), {
        x,
        y: startY + rowIndex * gapY,
        width: nodeWidth,
        height: nodeHeight,
        node
      })
    })
  }

  for (const edge of graph.edges) {
    const source = positions.get(String(edge.source))
    const target = positions.get(String(edge.target))
    if (!source || !target) {
      continue
    }

    const path = document.createElementNS("http://www.w3.org/2000/svg", "path")
    const startX = source.x + source.width
    const startY = source.y + source.height / 2
    const endX = target.x
    const endY = target.y + target.height / 2
    const curve = Math.max(36, (endX - startX) / 2)
    path.setAttribute(
      "d",
      `M ${startX} ${startY} C ${startX + curve} ${startY}, ${endX - curve} ${endY}, ${endX} ${endY}`
    )
    path.setAttribute("class", "graph-edge")
    if (edge.weight && edge.weight > 1) {
      path.setAttribute("stroke-width", String(2.4 + (edge.weight - 1) * 0.7))
    }
    els.graph.appendChild(path)
  }

  for (const entry of positions.values()) {
    const group = document.createElementNS("http://www.w3.org/2000/svg", "g")
    group.setAttribute("class", `node node-${entry.node.kind}`)
    group.setAttribute("tabindex", "0")

    const rect = document.createElementNS("http://www.w3.org/2000/svg", "rect")
    rect.setAttribute("x", String(entry.x))
    rect.setAttribute("y", String(entry.y))
    rect.setAttribute("width", String(entry.width))
    rect.setAttribute("height", String(entry.height))
    group.appendChild(rect)

    const title = document.createElementNS("http://www.w3.org/2000/svg", "text")
    title.setAttribute("x", String(entry.x + 14))
    title.setAttribute("y", String(entry.y + 24))
    title.setAttribute("class", "node-title")
    title.textContent = truncateLabel(getGraphNodeLabel(entry.node), 28)
    group.appendChild(title)

    const meta = document.createElementNS("http://www.w3.org/2000/svg", "text")
    meta.setAttribute("x", String(entry.x + 14))
    meta.setAttribute("y", String(entry.y + 43))
    meta.setAttribute("class", "node-meta")
    meta.textContent = getGraphNodeMeta(entry.node, isAreaGraph)
    group.appendChild(meta)

    const hint = document.createElementNS("http://www.w3.org/2000/svg", "title")
    hint.textContent = getGraphNodeHint(entry.node, isAreaGraph)
    group.appendChild(hint)

    group.addEventListener("mouseenter", () => {
      setGraphDetail(els, entry.node)
    })
    group.addEventListener("focus", () => {
      setGraphDetail(els, entry.node)
    })

    els.graph.appendChild(group)
  }

  setGraphDetail(els, graph.nodes[0])
}

export function setGraphDetail(els, node) {
  if (!node) {
    els.detailTitle.textContent = "Select a file card"
    els.detailMeta.textContent = "Hover the graph to inspect a file and its shortest propagation path."
    els.detailRisk.textContent = "-"
    els.detailDistance.textContent = "-"
    els.detailDependents.textContent = "-"
    els.detailDependencies.textContent = "-"
    els.detailPath.textContent = "-"
    return
  }

  const labels = {
    changed: "Changed file",
    impacted: "Impacted file",
    test: "Likely test",
    cycle: "Cycle member",
    aggregate: "Collapsed group"
  }
  const isAreaNode = !node.file

  els.detailTitle.textContent = isAreaNode ? node.label : node.file
  if (isAreaNode) {
    const sourceText = node.source_changes && node.source_changes.length
      ? node.source_changes.join(", ")
      : "none"
    const collapsedText = node.collapsed_count
      ? ` | ${node.collapsed_count} hidden low-risk files`
      : ""
    els.detailMeta.textContent =
      `${labels[node.kind] || "Impacted area"} | ${node.file_count} files | from ${sourceText}${collapsedText}`
  } else {
    const cycleText = node.in_cycle ? ` | cycle size ${node.cycle_size}` : ""
    els.detailMeta.textContent =
      `${labels[node.kind] || "Impacted file"} | area ${node.area} | from ${node.source_change}${cycleText}`
  }
  els.detailRisk.textContent = String(node.risk_score)
  els.detailDistance.textContent = String(node.distance)
  els.detailDependents.textContent = String(node.dependent_count)
  els.detailDependencies.textContent = String(node.dependency_count)
  els.detailPath.textContent = isAreaNode
    ? (node.representative_path || []).join(" -> ")
    : node.path_from_change.join(" -> ")
}

function getGraphNodeKey(node) {
  return node.file || node.id || node.area || node.label
}

function getGraphNodeLabel(node) {
  return node.file || node.label || node.area
}

function getGraphNodeMeta(node, isAreaGraph) {
  if (node.collapsed_count) {
    return `${node.collapsed_count} hidden | score ${node.risk_score}`
  }
  if (isAreaGraph) {
    return `score ${node.risk_score} | ${node.file_count} files`
  }
  return `score ${node.risk_score} | ${node.area}`
}

function getGraphNodeHint(node, isAreaGraph) {
  if (isAreaGraph) {
    const path = node.representative_path || []
    return `${node.label}\n${path.join(" -> ")}`
  }
  return `${node.file}\n${node.path_from_change.join(" -> ")}`
}
