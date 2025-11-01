export const API_BASE = import.meta.env.VITE_API_BASE || 'http://localhost:8000'

export async function health() {
  const res = await fetch(`${API_BASE}/api/health`)
  if (!res.ok) throw new Error(`health failed: ${res.status}`)
  return res.json()
}

export async function retrieve(question, k = 8, filters = null) {
  const res = await fetch(`${API_BASE}/api/retrieve`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(filters ? { question, k, filters } : { question, k })
  })
  if (!res.ok) throw new Error(`retrieve failed: ${res.status}`)
  return res.json()
}

export async function getTopics() {
  const res = await fetch(`${API_BASE}/api/topics`)
  if (!res.ok) throw new Error(`topics failed: ${res.status}`)
  return res.json()
}

export async function getPaperTopics(paper_id) {
  const res = await fetch(`${API_BASE}/api/papers/${paper_id}/topics`)
  if (!res.ok) throw new Error(`get topics failed: ${res.status}`)
  return res.json()
}

export async function setPaperTopics(paper_id, topics) {
  const res = await fetch(`${API_BASE}/api/papers/${paper_id}/topics`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ topics })
  })
  if (!res.ok) throw new Error(`set topics failed: ${res.status}`)
  return res.json()
}

export async function setPaperTopicsStructured(paper_id, primary, secondary = []) {
  const res = await fetch(`${API_BASE}/api/papers/${paper_id}/topics`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ primary, secondary })
  })
  if (!res.ok) throw new Error(`set topics failed: ${res.status}`)
  return res.json()
}

export async function autoTagPaper(paper_id) {
  const res = await fetch(`${API_BASE}/api/papers/${paper_id}/autotag`, { method: 'POST' })
  if (!res.ok) throw new Error(`autotag failed: ${res.status}`)
  return res.json()
}

export async function saveTopics(root) {
  const res = await fetch(`${API_BASE}/api/topics/save`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ root })
  })
  if (!res.ok) throw new Error(`save topics failed: ${res.status}`)
  return res.json()
}
