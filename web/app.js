import { getFilteredAnalysisView } from "./analysis_view.js"
import { renderImpactGraph, setGraphDetail } from "./graph.js"
import {
  debounce,
  fetchJson,
  inferArea,
  normalizeChangedFiles,
  parseOptionalInteger,
  safeJson
} from "./utils.js"

const state = {
  config: null,
  scan: null,
  analysis: null,
  changedFiles: [],
  resultFilters: {
    search: "",
    area: "__all__",
    graphMode: "files",
    hideTests: false,
    simplifyGraph: false
  }
}
const MAX_VISIBLE_FILE_ITEMS = 300
const MAX_SIMPLIFIED_GRAPH_NODES = 40
const STORAGE_KEY = "blast-radius-explorer:v1"

const els = {
  rootInput: document.getElementById("root-input"),
  demoRootButton: document.getElementById("demo-root-button"),
  loadFilesButton: document.getElementById("load-files-button"),
  scanStatsStrip: document.getElementById("scan-stats-strip"),
  scanStatus: document.getElementById("scan-status"),
  fileSearchInput: document.getElementById("file-search-input"),
  fileList: document.getElementById("file-list"),
  changedFilesInput: document.getElementById("changed-files-input"),
  selectionNote: document.getElementById("selection-note"),
  clearSelectionButton: document.getElementById("clear-selection-button"),
  analyzeButton: document.getElementById("analyze-button"),
  downloadJsonButton: document.getElementById("download-json-button"),
  downloadReportButton: document.getElementById("download-report-button"),
  maxDistanceInput: document.getElementById("max-distance-input"),
  analysisStatus: document.getElementById("analysis-status"),
  scanFileCount: document.getElementById("scan-file-count"),
  scanRootLabel: document.getElementById("scan-root-label"),
  selectedCount: document.getElementById("selected-count"),
  areaCount: document.getElementById("area-count"),
  resultsShell: document.getElementById("results-shell"),
  resultSearchInput: document.getElementById("result-search-input"),
  areaFilterSelect: document.getElementById("area-filter-select"),
  graphModeSelect: document.getElementById("graph-mode-select"),
  hideTestsCheckbox: document.getElementById("hide-tests-checkbox"),
  simplifyGraphCheckbox: document.getElementById("simplify-graph-checkbox"),
  viewSummary: document.getElementById("view-summary"),
  missingCallout: document.getElementById("missing-callout"),
  statsGrid: document.getElementById("stats-grid"),
  areaGrid: document.getElementById("area-grid"),
  testsList: document.getElementById("tests-list"),
  clustersList: document.getElementById("clusters-list"),
  graph: document.getElementById("impact-graph"),
  detailTitle: document.getElementById("detail-title"),
  detailMeta: document.getElementById("detail-meta"),
  detailRisk: document.getElementById("detail-risk"),
  detailDistance: document.getElementById("detail-distance"),
  detailDependents: document.getElementById("detail-dependents"),
  detailDependencies: document.getElementById("detail-dependencies"),
  detailPath: document.getElementById("detail-path"),
  tableBody: document.getElementById("table-body")
}

document.addEventListener("DOMContentLoaded", () => {
  bindEvents()
  initializeApp()
})

function bindEvents() {
  const debouncedRenderFileList = debounce(() => {
    renderFileList()
  }, 120)
  const debouncedRenderFilteredAnalysis = debounce(() => {
    renderFilteredAnalysis()
  }, 120)
  const debouncedSavePreferences = debounce(() => {
    savePreferences()
  }, 160)

  els.demoRootButton.addEventListener("click", () => {
    if (!state.config) {
      return
    }
    els.rootInput.value = state.config.default_root
    savePreferences()
    loadFiles()
  })

  els.loadFilesButton.addEventListener("click", () => {
    savePreferences()
    loadFiles()
  })

  els.fileSearchInput.addEventListener("input", () => {
    debouncedRenderFileList()
  })

  els.changedFilesInput.addEventListener("input", () => {
    state.changedFiles = normalizeChangedFiles(els.changedFilesInput.value)
    updateSelectionSummary()
    savePreferences()
    debouncedRenderFileList()
  })

  els.clearSelectionButton.addEventListener("click", () => {
    setChangedFiles([])
    setStatus(els.analysisStatus, "", "")
  })

  els.analyzeButton.addEventListener("click", () => {
    analyzeSelection()
  })

  els.downloadReportButton.addEventListener("click", () => {
    downloadReport()
  })

  els.downloadJsonButton.addEventListener("click", () => {
    downloadJson()
  })

  els.resultSearchInput.addEventListener("input", () => {
    state.resultFilters.search = els.resultSearchInput.value.trim().toLowerCase()
    savePreferences()
    debouncedRenderFilteredAnalysis()
  })

  els.areaFilterSelect.addEventListener("change", () => {
    state.resultFilters.area = els.areaFilterSelect.value
    savePreferences()
    renderFilteredAnalysis()
  })

  els.graphModeSelect.addEventListener("change", () => {
    state.resultFilters.graphMode = els.graphModeSelect.value
    savePreferences()
    renderFilteredAnalysis()
  })

  els.hideTestsCheckbox.addEventListener("change", () => {
    state.resultFilters.hideTests = els.hideTestsCheckbox.checked
    savePreferences()
    renderFilteredAnalysis()
  })

  els.simplifyGraphCheckbox.addEventListener("change", () => {
    state.resultFilters.simplifyGraph = els.simplifyGraphCheckbox.checked
    savePreferences()
    renderFilteredAnalysis()
  })

  els.rootInput.addEventListener("input", debouncedSavePreferences)
  els.maxDistanceInput.addEventListener("input", debouncedSavePreferences)
}

async function initializeApp() {
  try {
    const config = await fetchJson("/api/config")
    state.config = config
    const saved = loadPreferences()
    applyPreferences(saved, config.default_root)
    await loadFiles(true)
  } catch (error) {
    setStatus(els.scanStatus, error.message, "error")
  }
}

async function loadFiles(initialLoad = false) {
  const requestedRoot = els.rootInput.value.trim()
  if (!requestedRoot) {
    setStatus(els.scanStatus, "Enter a root folder to scan.", "error")
    return
  }

  setStatus(els.scanStatus, "Scanning source files...", "")
  els.loadFilesButton.disabled = true

  try {
    const payload = await fetchJson(`/api/scan?root=${encodeURIComponent(requestedRoot)}`)
    state.scan = payload
    els.rootInput.value = payload.root

    const availableFiles = new Set(payload.files.map((item) => item.path))
    const preservedSelection = state.changedFiles.filter((path) => availableFiles.has(path))
    setChangedFiles(preservedSelection, { rerenderFiles: false })
    savePreferences()

    renderScanSummary()
    renderFileList()
    setStatus(
      els.scanStatus,
      `Loaded ${payload.stats.files_scanned} source files from ${payload.root}.`,
      "success"
    )

    if (!initialLoad) {
      clearResults()
    }
  } catch (error) {
    state.scan = null
    renderScanSummary()
    renderFileList()
    clearResults()
    setStatus(els.scanStatus, error.message, "error")
  } finally {
    els.loadFilesButton.disabled = false
  }
}

async function analyzeSelection() {
  if (!state.scan) {
    setStatus(els.analysisStatus, "Load a codebase before running the analysis.", "error")
    return
  }

  state.changedFiles = normalizeChangedFiles(els.changedFilesInput.value)
  setChangedFiles(state.changedFiles)

  if (!state.changedFiles.length) {
    setStatus(els.analysisStatus, "Select or type at least one changed file.", "error")
    return
  }

  const maxDistance = parseOptionalInteger(els.maxDistanceInput.value)
  if (Number.isNaN(maxDistance)) {
    setStatus(els.analysisStatus, "Max distance must be a whole number.", "error")
    return
  }

  els.analyzeButton.disabled = true
  els.downloadJsonButton.disabled = true
  els.downloadReportButton.disabled = true
  setStatus(els.analysisStatus, "Analyzing blast radius...", "")

  try {
    const payload = await fetchJson("/api/analyze", {
      method: "POST",
      headers: {
        "Content-Type": "application/json"
      },
      body: JSON.stringify({
        root: els.rootInput.value.trim(),
        changed_files: state.changedFiles,
        max_distance: maxDistance
      })
    })

    state.analysis = payload
    renderAnalysis()
    setStatus(
      els.analysisStatus,
      `Analyzed ${state.changedFiles.length} changed file${state.changedFiles.length === 1 ? "" : "s"}.`,
      "success"
    )
    els.downloadJsonButton.disabled = false
    els.downloadReportButton.disabled = false
  } catch (error) {
    clearResults()
    setStatus(els.analysisStatus, error.message, "error")
  } finally {
    els.analyzeButton.disabled = false
  }
}

function downloadJson() {
  if (!state.analysis) {
    return
  }

  const blob = new Blob(
    [JSON.stringify(state.analysis, null, 2)],
    { type: "application/json" }
  )
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement("a")
  anchor.href = url
  anchor.download = "blast_radius_analysis.json"
  document.body.appendChild(anchor)
  anchor.click()
  anchor.remove()
  URL.revokeObjectURL(url)
  setStatus(els.analysisStatus, "Downloaded the JSON analysis.", "success")
}

async function downloadReport() {
  if (!state.scan) {
    return
  }

  state.changedFiles = normalizeChangedFiles(els.changedFilesInput.value)
  setChangedFiles(state.changedFiles)

  if (!state.changedFiles.length) {
    setStatus(els.analysisStatus, "Select at least one changed file before downloading a report.", "error")
    return
  }

  const maxDistance = parseOptionalInteger(els.maxDistanceInput.value)
  if (Number.isNaN(maxDistance)) {
    setStatus(els.analysisStatus, "Max distance must be a whole number.", "error")
    return
  }

  els.downloadReportButton.disabled = true
  setStatus(els.analysisStatus, "Generating HTML report...", "")

  try {
    const response = await fetch("/api/report", {
      method: "POST",
      headers: {
        "Content-Type": "application/json"
      },
      body: JSON.stringify({
        root: els.rootInput.value.trim(),
        changed_files: state.changedFiles,
        max_distance: maxDistance
      })
    })

    if (!response.ok) {
      const payload = await safeJson(response)
      throw new Error(payload.error || "Could not generate the HTML report.")
    }

    const blob = await response.blob()
    const url = URL.createObjectURL(blob)
    const anchor = document.createElement("a")
    anchor.href = url
    anchor.download = "blast_radius_report.html"
    document.body.appendChild(anchor)
    anchor.click()
    anchor.remove()
    URL.revokeObjectURL(url)

    setStatus(els.analysisStatus, "Downloaded the HTML report.", "success")
  } catch (error) {
    setStatus(els.analysisStatus, error.message, "error")
  } finally {
    els.downloadReportButton.disabled = false
  }
}

function renderScanSummary() {
  if (!state.scan) {
    els.scanFileCount.textContent = "0 files"
    els.scanRootLabel.textContent = "Pick a root folder and load its source files."
    els.selectedCount.textContent = String(state.changedFiles.length)
    els.areaCount.textContent = "0"
    els.scanStatsStrip.innerHTML = ""
    appendMiniPill(els.scanStatsStrip, "Waiting for a scan...")
    return
  }

  els.scanFileCount.textContent = `${state.scan.stats.files_scanned} files`
  els.scanRootLabel.textContent = state.scan.root
  els.selectedCount.textContent = String(state.changedFiles.length)
  els.areaCount.textContent = String(state.scan.stats.areas)

  els.scanStatsStrip.innerHTML = ""
  appendMiniPill(els.scanStatsStrip, `${state.scan.stats.files_scanned} source files`)
  appendMiniPill(els.scanStatsStrip, `${state.scan.stats.test_files} tests`)
  appendMiniPill(els.scanStatsStrip, `${state.scan.stats.areas} areas`)
}

function renderFileList() {
  els.fileList.innerHTML = ""

  if (!state.scan || !state.scan.files.length) {
    const empty = document.createElement("div")
    empty.className = "empty"
    empty.textContent = "Load files to start exploring the codebase."
    els.fileList.appendChild(empty)
    return
  }

  const query = els.fileSearchInput.value.trim().toLowerCase()
  const selected = new Set(state.changedFiles)
  const matches = state.scan.files.filter((item) => {
    if (!query) {
      return true
    }
    return item.path.toLowerCase().includes(query) || item.area.toLowerCase().includes(query)
  })
  matches.sort((left, right) => {
    const leftSelected = selected.has(left.path) ? 1 : 0
    const rightSelected = selected.has(right.path) ? 1 : 0
    if (leftSelected !== rightSelected) {
      return rightSelected - leftSelected
    }
    return left.path.localeCompare(right.path)
  })

  if (!matches.length) {
    const empty = document.createElement("div")
    empty.className = "empty"
    empty.textContent = "No files matched the current search."
    els.fileList.appendChild(empty)
    return
  }

  if (matches.length > MAX_VISIBLE_FILE_ITEMS) {
    const notice = document.createElement("div")
    notice.className = "empty"
    notice.textContent =
      `Showing the first ${MAX_VISIBLE_FILE_ITEMS} of ${matches.length} matching files. Narrow the search to see more.`
    els.fileList.appendChild(notice)
  }

  for (const item of matches.slice(0, MAX_VISIBLE_FILE_ITEMS)) {
    const button = document.createElement("button")
    button.type = "button"
    button.className = "file-item"
    if (selected.has(item.path)) {
      button.classList.add("selected")
    }

    const title = document.createElement("span")
    title.className = "file-title"
    title.textContent = item.path
    button.appendChild(title)

    const meta = document.createElement("div")
    meta.className = "file-meta"

    const areaTag = document.createElement("span")
    areaTag.className = "tag tag-area"
    areaTag.textContent = item.area
    meta.appendChild(areaTag)

    if (item.is_test) {
      const testTag = document.createElement("span")
      testTag.className = "tag tag-test"
      testTag.textContent = "test"
      meta.appendChild(testTag)
    }

    button.appendChild(meta)
    button.addEventListener("click", () => {
      toggleChangedFile(item.path)
    })

    els.fileList.appendChild(button)
  }
}

function renderAnalysis() {
  syncFilterControls()
  els.resultsShell.classList.remove("hidden")
  renderMissingCallout(state.analysis.missing_files)
  populateAreaFilter(state.analysis.result.impacted_areas)
  renderFilteredAnalysis()
}

function syncFilterControls() {
  els.resultSearchInput.value = state.resultFilters.search
  els.areaFilterSelect.value = state.resultFilters.area
  els.graphModeSelect.value = state.resultFilters.graphMode
  els.hideTestsCheckbox.checked = state.resultFilters.hideTests
  els.simplifyGraphCheckbox.checked = state.resultFilters.simplifyGraph
}

function populateAreaFilter(areas) {
  const currentValue = state.resultFilters.area
  els.areaFilterSelect.innerHTML = ""

  const allOption = document.createElement("option")
  allOption.value = "__all__"
  allOption.textContent = "All areas"
  els.areaFilterSelect.appendChild(allOption)

  for (const area of areas) {
    const option = document.createElement("option")
    option.value = area.area
    option.textContent = `${area.area} (${area.file_count})`
    els.areaFilterSelect.appendChild(option)
  }

  const validValues = new Set(["__all__", ...areas.map((item) => item.area)])
  state.resultFilters.area = validValues.has(currentValue) ? currentValue : "__all__"
  els.areaFilterSelect.value = state.resultFilters.area
}

function renderFilteredAnalysis() {
  if (!state.analysis) {
    return
  }

  const view = getFilteredAnalysisView(
    state.analysis.result,
    state.resultFilters,
    MAX_SIMPLIFIED_GRAPH_NODES
  )
  const result = state.analysis.result
  const cards = [
    { label: "Files Scanned", value: result.graph_stats.files_scanned },
    { label: "Dependency Edges", value: result.graph_stats.edges },
    { label: "Visible Files", value: view.impacted.length },
    { label: "Visible Tests", value: view.prioritizedTests.length },
    { label: "Visible Areas", value: view.impactedAreas.length },
    { label: "Graph Mode", value: state.resultFilters.graphMode === "areas" ? "Areas" : "Files" }
  ]

  renderStatCards(cards)
  renderAreaCards(view.impactedAreas)
  renderPrioritizedTests(
    els.testsList,
    view.prioritizedTests,
    "No test files were reached in the current filtered view."
  )
  renderSimpleList(
    els.clustersList,
    view.coupledClusters,
    "No strongly coupled clusters were detected."
  )
  renderImpactTable(view.impacted)
  renderImpactGraph(els, view.graph, state.resultFilters.graphMode)
  renderViewSummary(view)
}

function renderViewSummary(view) {
  const fragments = [
    `Showing ${view.impacted.length} impacted file${view.impacted.length === 1 ? "" : "s"}`
  ]

  if (state.resultFilters.area !== "__all__") {
    fragments.push(`within ${state.resultFilters.area}`)
  }
  if (state.resultFilters.hideTests) {
    fragments.push("with tests hidden")
  }
  if (view.hiddenGraphNodes > 0) {
    fragments.push(`with ${view.hiddenGraphNodes} graph nodes collapsed`)
  }
  if (state.resultFilters.search) {
    fragments.push(`matching "${state.resultFilters.search}"`)
  }
  fragments.push(`using the ${view.graphMode === "areas" ? "area" : "file"} graph`)
  if (view.hiddenCount > 0) {
    fragments.push(`(${view.hiddenCount} hidden by filters)`)
  }

  els.viewSummary.textContent = fragments.join(" ")
}

function renderMissingCallout(missingFiles) {
  els.missingCallout.innerHTML = ""

  if (!missingFiles.length) {
    els.missingCallout.classList.add("hidden")
    return
  }

  els.missingCallout.className = "callout"

  const title = document.createElement("h3")
  title.textContent = "Files Not Found"
  els.missingCallout.appendChild(title)

  const text = document.createElement("p")
  text.textContent = "These changed paths were not present in the scanned graph."
  els.missingCallout.appendChild(text)

  const list = document.createElement("ul")
  list.className = "list-clean"
  for (const item of missingFiles) {
    const li = document.createElement("li")
    li.textContent = item
    list.appendChild(li)
  }
  els.missingCallout.appendChild(list)
}

function renderStatCards(cards) {
  els.statsGrid.innerHTML = ""
  for (const card of cards) {
    const article = document.createElement("article")
    article.className = "stat-card"

    const label = document.createElement("p")
    label.className = "stat-label"
    label.textContent = card.label

    const value = document.createElement("p")
    value.className = "stat-value"
    value.textContent = String(card.value)

    article.appendChild(label)
    article.appendChild(value)
    els.statsGrid.appendChild(article)
  }
}

function renderAreaCards(areas) {
  els.areaGrid.innerHTML = ""

  if (!areas.length) {
    const empty = document.createElement("div")
    empty.className = "empty"
    empty.textContent = "No impacted areas were detected."
    els.areaGrid.appendChild(empty)
    return
  }

  for (const area of areas) {
    const article = document.createElement("button")
    article.type = "button"
    article.className = "area-card"
    if (state.resultFilters.area === area.area) {
      article.classList.add("selected")
    }

    const title = document.createElement("strong")
    title.textContent = area.area
    article.appendChild(title)

    const meta = document.createElement("p")
    meta.textContent =
      `${area.file_count} files, ${area.test_count} tests` +
      (area.changed_count ? `, ${area.changed_count} changed` : "")
    article.appendChild(meta)

    const risk = document.createElement("p")
    risk.textContent = `Closest d=${area.closest_distance}, peak score ${area.highest_risk_score}`
    article.appendChild(risk)

    article.addEventListener("click", () => {
      state.resultFilters.area =
        state.resultFilters.area === area.area ? "__all__" : area.area
      els.areaFilterSelect.value = state.resultFilters.area
      savePreferences()
      renderFilteredAnalysis()
    })

    els.areaGrid.appendChild(article)
  }
}

function renderSimpleList(target, items, emptyMessage) {
  target.innerHTML = ""

  if (!items.length) {
    const empty = document.createElement("li")
    empty.className = "empty"
    empty.textContent = emptyMessage
    target.appendChild(empty)
    return
  }

  for (const item of items) {
    const li = document.createElement("li")
    li.textContent = item
    target.appendChild(li)
  }
}

function renderPrioritizedTests(target, tests, emptyMessage) {
  target.innerHTML = ""

  if (!tests.length) {
    const empty = document.createElement("li")
    empty.className = "empty"
    empty.textContent = emptyMessage
    target.appendChild(empty)
    return
  }

  for (const test of tests) {
    const li = document.createElement("li")
    li.className = "test-item"

    const title = document.createElement("strong")
    title.textContent = test.file
    li.appendChild(title)

    const meta = document.createElement("div")
    meta.className = "file-meta"
    meta.textContent =
      `priority ${test.priority_score} | from ${test.source_change} | distance ${test.distance}`
    li.appendChild(meta)

    if (test.reasons && test.reasons.length) {
      const details = document.createElement("details")
      details.className = "reason-panel"

      const summary = document.createElement("summary")
      summary.textContent = "Why this test is high priority"
      details.appendChild(summary)

      const list = document.createElement("ul")
      list.className = "reason-list"
      for (const reason of test.reasons) {
        const reasonItem = document.createElement("li")
        reasonItem.textContent = reason
        list.appendChild(reasonItem)
      }
      details.appendChild(list)
      li.appendChild(details)
    }

    target.appendChild(li)
  }
}

function renderImpactTable(impacted) {
  els.tableBody.innerHTML = ""

  if (!impacted.length) {
    const row = document.createElement("tr")
    const cell = document.createElement("td")
    cell.colSpan = 8
    cell.textContent = "No impacted files match the current filters."
    row.appendChild(cell)
    els.tableBody.appendChild(row)
    return
  }

  for (const item of impacted) {
    const row = document.createElement("tr")
    appendCell(row, item.file)
    appendCell(row, inferArea(item.file))
    appendCell(row, String(item.distance))
    appendCell(row, String(item.risk_score))
    appendCell(row, String(item.dependent_count))
    appendCell(row, String(item.dependency_count))

    const kindCell = document.createElement("td")
    const badgeWrap = document.createElement("div")
    badgeWrap.className = "table-badges"

    const badges = []
    if (item.distance === 0) {
      badges.push({ label: "changed", className: "badge-change" })
    } else {
      badges.push({ label: "impacted", className: "badge-impacted" })
    }
    if (item.is_test) {
      badges.push({ label: "test", className: "badge-test" })
    }
    if (item.in_cycle) {
      badges.push({ label: "cycle", className: "badge-cycle" })
    }

    for (const badge of badges) {
      const span = document.createElement("span")
      span.className = `table-badge ${badge.className}`
      span.textContent = badge.label
      badgeWrap.appendChild(span)
    }
    kindCell.appendChild(badgeWrap)
    row.appendChild(kindCell)

    appendCell(row, item.path_from_change.join(" -> "))
    els.tableBody.appendChild(row)
  }
}

function toggleChangedFile(path) {
  const next = [...state.changedFiles]
  const existingIndex = next.indexOf(path)
  if (existingIndex >= 0) {
    next.splice(existingIndex, 1)
  } else {
    next.push(path)
  }
  setChangedFiles(next)
}

function setChangedFiles(paths, options = {}) {
  state.changedFiles = normalizeChangedFiles(paths.join ? paths.join("\n") : String(paths || ""))
  els.changedFilesInput.value = state.changedFiles.join("\n")
  updateSelectionSummary()
  if (options.persist !== false) {
    savePreferences()
  }
  if (options.rerenderFiles !== false) {
    renderFileList()
  }
}

function updateSelectionSummary() {
  els.selectedCount.textContent = String(state.changedFiles.length)
  if (state.changedFiles.length) {
    els.selectionNote.textContent =
      `${state.changedFiles.length} changed file${state.changedFiles.length === 1 ? "" : "s"} selected.`
  } else {
    els.selectionNote.textContent = "No files selected yet."
  }
}

function loadPreferences() {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY)
    return raw ? JSON.parse(raw) : {}
  } catch (error) {
    return {}
  }
}

function applyPreferences(saved, defaultRoot) {
  const root = typeof saved.root === "string" && saved.root.trim()
    ? saved.root.trim()
    : defaultRoot
  els.rootInput.value = root
  els.maxDistanceInput.value =
    saved.maxDistance === null || saved.maxDistance === undefined
      ? ""
      : String(saved.maxDistance)

  if (Array.isArray(saved.changedFiles)) {
    setChangedFiles(saved.changedFiles, { rerenderFiles: false, persist: false })
  }

  if (saved.resultFilters && typeof saved.resultFilters === "object") {
    state.resultFilters = {
      search: typeof saved.resultFilters.search === "string"
        ? saved.resultFilters.search
        : "",
      area: typeof saved.resultFilters.area === "string"
        ? saved.resultFilters.area
        : "__all__",
      graphMode: saved.resultFilters.graphMode === "areas" ? "areas" : "files",
      hideTests: Boolean(saved.resultFilters.hideTests),
      simplifyGraph: Boolean(saved.resultFilters.simplifyGraph)
    }
  }
  syncFilterControls()
}

function savePreferences() {
  try {
    window.localStorage.setItem(
      STORAGE_KEY,
      JSON.stringify({
        root: els.rootInput.value.trim(),
        changedFiles: state.changedFiles,
        maxDistance: els.maxDistanceInput.value.trim(),
        resultFilters: state.resultFilters
      })
    )
  } catch (error) {
    // Storage can be disabled in some browser contexts; the app should still work.
  }
}

function appendCell(row, text) {
  const cell = document.createElement("td")
  cell.textContent = text
  row.appendChild(cell)
}

function appendMiniPill(target, text) {
  const span = document.createElement("span")
  span.className = "mini-pill"
  span.textContent = text
  target.appendChild(span)
}

function clearResults() {
  state.analysis = null
  els.resultsShell.classList.add("hidden")
  els.downloadJsonButton.disabled = true
  els.downloadReportButton.disabled = true
  state.resultFilters = {
    search: "",
    area: "__all__",
    graphMode: "files",
    hideTests: false,
    simplifyGraph: false
  }
  syncFilterControls()
  els.viewSummary.textContent = "Showing the full impact set."
  els.missingCallout.className = "hidden"
  els.missingCallout.innerHTML = ""
  els.statsGrid.innerHTML = ""
  els.areaGrid.innerHTML = ""
  els.testsList.innerHTML = ""
  els.clustersList.innerHTML = ""
  els.tableBody.innerHTML = ""
  els.graph.innerHTML = ""
  els.areaFilterSelect.innerHTML = '<option value="__all__">All areas</option>'
  setGraphDetail(els, null)
}

function setStatus(target, message, tone) {
  target.textContent = message
  target.className = "status-line"
  if (tone) {
    target.classList.add(tone)
  }
}




