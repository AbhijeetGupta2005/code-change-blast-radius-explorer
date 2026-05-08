import { inferArea } from "./utils.js"

export function getFilteredAnalysisView(result, filters, maxSimplifiedGraphNodes) {
  const areaFilter = filters.area
  const search = filters.search
  const hideTests = filters.hideTests

  const impacted = result.impacted.filter((item) => {
    const area = inferArea(item.file)
    if (areaFilter !== "__all__" && area !== areaFilter) {
      return false
    }
    if (hideTests && item.is_test) {
      return false
    }
    if (search) {
      const haystack = `${item.file} ${area}`.toLowerCase()
      if (!haystack.includes(search)) {
        return false
      }
    }
    return true
  })

  const visibleFiles = new Set(impacted.map((item) => item.file))
  const graph = {
    nodes: result.impact_graph.nodes.filter((node) => visibleFiles.has(node.file)),
    edges: result.impact_graph.edges.filter(
      (edge) => visibleFiles.has(edge.source) && visibleFiles.has(edge.target)
    )
  }
  const impactedAreas = summarizeAreasFromImpacted(impacted)
  const prioritizedTests = result.prioritized_tests.filter((item) => {
    if (!visibleFiles.has(item.file)) {
      return false
    }
    if (areaFilter !== "__all__" && inferArea(item.file) !== areaFilter) {
      return false
    }
    if (search) {
      const haystack = `${item.file} ${item.source_change}`.toLowerCase()
      if (!haystack.includes(search)) {
        return false
      }
    }
    return true
  })
  const areaGraph = buildAreaGraphFromFileGraph(graph)
  const graphMode = filters.graphMode
  const visibleGraph = graphMode === "areas"
    ? { graph: areaGraph, hiddenCount: 0 }
    : maybeSimplifyFileGraph(graph, filters, maxSimplifiedGraphNodes)

  return {
    impacted,
    impactedAreas,
    prioritizedTests,
    coupledClusters: filterCoupledClusters(result.coupled_components, visibleFiles),
    graph: visibleGraph.graph,
    graphMode,
    hiddenGraphNodes: visibleGraph.hiddenCount,
    hiddenCount: result.impacted.length - impacted.length
  }
}

function maybeSimplifyFileGraph(graph, filters, maxNodes) {
  if (!filters.simplifyGraph || graph.nodes.length <= maxNodes) {
    return { graph, hiddenCount: 0 }
  }

  const required = new Set(
    graph.nodes
      .filter((node) => node.distance === 0 || node.is_test || node.in_cycle)
      .map((node) => node.file)
  )
  const ranked = [...graph.nodes].sort((left, right) => {
    if (right.risk_score !== left.risk_score) {
      return right.risk_score - left.risk_score
    }
    if (left.distance !== right.distance) {
      return left.distance - right.distance
    }
    return left.file.localeCompare(right.file)
  })

  for (const node of ranked) {
    if (required.size >= maxNodes) {
      break
    }
    required.add(node.file)
  }

  const keptNodes = graph.nodes.filter((node) => required.has(node.file))
  const hiddenNodes = graph.nodes.filter((node) => !required.has(node.file))
  if (!hiddenNodes.length) {
    return { graph, hiddenCount: 0 }
  }

  const hiddenByDistance = new Map()
  for (const node of hiddenNodes) {
    const bucket = hiddenByDistance.get(node.distance) || []
    bucket.push(node)
    hiddenByDistance.set(node.distance, bucket)
  }

  const aggregateNodes = Array.from(hiddenByDistance.entries()).map(([distance, nodes]) => {
    const representative = [...nodes].sort((left, right) => {
      if (right.risk_score !== left.risk_score) {
        return right.risk_score - left.risk_score
      }
      return left.file.localeCompare(right.file)
    })[0]
    const sourceChanges = Array.from(new Set(nodes.map((node) => node.source_change))).sort()
    return {
      id: `collapsed-${distance}`,
      label: `${nodes.length} hidden files`,
      distance,
      risk_score: representative.risk_score,
      file_count: nodes.length,
      test_count: nodes.filter((node) => node.is_test).length,
      changed_count: 0,
      cycle_count: nodes.filter((node) => node.in_cycle).length,
      dependent_count: nodes.reduce((sum, node) => sum + node.dependent_count, 0),
      dependency_count: nodes.reduce((sum, node) => sum + node.dependency_count, 0),
      representative_path: representative.path_from_change,
      source_changes: sourceChanges,
      kind: "aggregate",
      collapsed_count: nodes.length
    }
  })

  const hiddenLookup = new Map()
  for (const node of hiddenNodes) {
    hiddenLookup.set(node.file, `collapsed-${node.distance}`)
  }

  const edgeKeys = new Set()
  const edges = []
  for (const edge of graph.edges) {
    const source = hiddenLookup.get(edge.source) || edge.source
    const target = hiddenLookup.get(edge.target) || edge.target
    if (source === target) {
      continue
    }
    const key = `${source}->${target}`
    if (edgeKeys.has(key)) {
      continue
    }
    edgeKeys.add(key)
    edges.push({ source, target })
  }

  return {
    graph: {
      nodes: [...keptNodes, ...aggregateNodes].sort((left, right) => {
        if (left.distance !== right.distance) {
          return left.distance - right.distance
        }
        if (right.risk_score !== left.risk_score) {
          return right.risk_score - left.risk_score
        }
        return String(left.file || left.id).localeCompare(String(right.file || right.id))
      }),
      edges
    },
    hiddenCount: hiddenNodes.length
  }
}

function summarizeAreasFromImpacted(impacted) {
  const buckets = new Map()

  for (const item of impacted) {
    const area = inferArea(item.file)
    const entry = buckets.get(area) || {
      area,
      file_count: 0,
      test_count: 0,
      changed_count: 0,
      closest_distance: item.distance,
      highest_risk_score: item.risk_score
    }
    entry.file_count += 1
    entry.test_count += item.is_test ? 1 : 0
    entry.changed_count += item.distance === 0 ? 1 : 0
    entry.closest_distance = Math.min(entry.closest_distance, item.distance)
    entry.highest_risk_score = Math.max(entry.highest_risk_score, item.risk_score)
    buckets.set(area, entry)
  }

  return Array.from(buckets.values()).sort((left, right) => {
    if (left.closest_distance !== right.closest_distance) {
      return left.closest_distance - right.closest_distance
    }
    if (left.file_count !== right.file_count) {
      return right.file_count - left.file_count
    }
    return left.area.localeCompare(right.area)
  })
}

function filterCoupledClusters(clusters, visibleFiles) {
  const filtered = []
  for (const cluster of clusters) {
    const visibleMembers = cluster.filter((item) => visibleFiles.has(item))
    if (visibleMembers.length > 1) {
      filtered.push(visibleMembers.join(", "))
    }
  }
  return filtered
}

function buildAreaGraphFromFileGraph(graph) {
  const nodeBuckets = new Map()
  const fileToArea = new Map()

  for (const node of graph.nodes) {
    const area = node.area || inferArea(node.file)
    fileToArea.set(node.file, area)
    const entry = nodeBuckets.get(area) || {
      id: area,
      area,
      label: area,
      distance: node.distance,
      risk_score: node.risk_score,
      file_count: 0,
      test_count: 0,
      changed_count: 0,
      cycle_count: 0,
      dependent_count: 0,
      dependency_count: 0,
      representative_path: [...node.path_from_change],
      source_changes: [],
      kind: "impacted"
    }
    entry.file_count += 1
    entry.test_count += node.is_test ? 1 : 0
    entry.changed_count += node.distance === 0 ? 1 : 0
    entry.cycle_count += node.in_cycle ? 1 : 0
    entry.dependent_count += node.dependent_count
    entry.dependency_count += node.dependency_count
    entry.distance = Math.min(entry.distance, node.distance)
    if (node.risk_score > entry.risk_score) {
      entry.risk_score = node.risk_score
    }
    if (node.path_from_change.length < entry.representative_path.length) {
      entry.representative_path = [...node.path_from_change]
    }
    if (!entry.source_changes.includes(node.source_change)) {
      entry.source_changes.push(node.source_change)
    }
    nodeBuckets.set(area, entry)
  }

  for (const entry of nodeBuckets.values()) {
    entry.source_changes.sort()
    if (entry.changed_count > 0) {
      entry.kind = "changed"
    } else if (entry.test_count === entry.file_count && entry.file_count > 0) {
      entry.kind = "test"
    } else if (entry.cycle_count > 0) {
      entry.kind = "cycle"
    }
  }

  const edgeWeights = new Map()
  for (const edge of graph.edges) {
    const sourceArea = fileToArea.get(edge.source)
    const targetArea = fileToArea.get(edge.target)
    if (!sourceArea || !targetArea || sourceArea === targetArea) {
      continue
    }
    const key = `${sourceArea}=>${targetArea}`
    edgeWeights.set(key, (edgeWeights.get(key) || 0) + 1)
  }

  const nodes = Array.from(nodeBuckets.values()).sort((left, right) => {
    if (left.distance !== right.distance) {
      return left.distance - right.distance
    }
    if (left.risk_score !== right.risk_score) {
      return right.risk_score - left.risk_score
    }
    return left.area.localeCompare(right.area)
  })
  const edges = Array.from(edgeWeights.entries()).map(([key, weight]) => {
    const [source, target] = key.split("=>")
    return { source, target, weight }
  })

  return { nodes, edges }
}
