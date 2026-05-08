export function debounce(callback, delay) {
  let timerId = null
  return (...args) => {
    window.clearTimeout(timerId)
    timerId = window.setTimeout(() => {
      callback(...args)
    }, delay)
  }
}

export async function fetchJson(url, options = {}) {
  const response = await fetch(url, options)
  const payload = await safeJson(response)
  if (!response.ok) {
    throw new Error(payload.error || `Request failed with status ${response.status}.`)
  }
  return payload
}

export async function safeJson(response) {
  const text = await response.text()
  if (!text) {
    return {}
  }
  try {
    return JSON.parse(text)
  } catch (error) {
    return { error: text }
  }
}

export function normalizeChangedFiles(source) {
  const text = Array.isArray(source) ? source.join("\n") : String(source || "")
  const seen = new Set()
  const normalized = []

  for (const rawLine of text.split(/\r?\n/)) {
    const cleaned = rawLine.trim().replace(/\\/g, "/")
    if (!cleaned || seen.has(cleaned)) {
      continue
    }
    seen.add(cleaned)
    normalized.push(cleaned)
  }
  return normalized
}

export function parseOptionalInteger(rawValue) {
  const cleaned = String(rawValue || "").trim()
  if (!cleaned) {
    return null
  }

  const value = Number(cleaned)
  if (!Number.isInteger(value) || value < 0) {
    return Number.NaN
  }
  return value
}

export function inferArea(path) {
  const normalized = String(path || "")
  const slashIndex = normalized.indexOf("/")
  if (slashIndex === -1) {
    return "(root)"
  }
  return normalized.slice(0, slashIndex)
}

export function truncateLabel(text, limit) {
  if (text.length <= limit) {
    return text
  }
  return `${text.slice(0, limit - 3)}...`
}
