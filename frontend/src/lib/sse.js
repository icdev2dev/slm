// Minimal SSE parser for fetch-based streaming (supports POST)
export async function streamSSE(url, { method = 'GET', headers = {}, body = undefined } = {}, onEvent) {
  const controller = new AbortController()
  const res = await fetch(url, { method, headers, body, signal: controller.signal })
  if (!res.ok || !res.body) throw new Error(`SSE fetch failed: ${res.status}`)

  const reader = res.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''
  let eventType = 'message'
  let eventData = ''

  const flush = () => {
    if (eventData) {
      const data = eventData.trim()
      try {
        const parsed = JSON.parse(data)
        onEvent?.({ event: eventType, data: parsed })
      } catch {
        onEvent?.({ event: eventType, data })
      }
    }
    eventType = 'message'
    eventData = ''
  }

  try {
    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      let idx
      while ((idx = buffer.indexOf('\n')) >= 0) {
        const line = buffer.slice(0, idx)
        buffer = buffer.slice(idx + 1)
        if (line.startsWith(':')) {
          // comment/heartbeat, ignore
          continue
        } else if (line.startsWith('event:')) {
          eventType = line.slice(6).trim()
        } else if (line.startsWith('data:')) {
          eventData += line.slice(5).trim() + '\n'
        } else if (line.trim() === '') {
          flush()
        }
      }
    }
    // flush remaining
    if (buffer.trim() !== '') {
      // ensure trailing newline flush
      buffer += '\n'
      let idx
      while ((idx = buffer.indexOf('\n')) >= 0) {
        const line = buffer.slice(0, idx)
        buffer = buffer.slice(idx + 1)
        if (line.trim() === '') flush()
      }
    }
  } finally {
    controller.abort()
  }
}

