<script>
  import { API_BASE, health, getTopics } from '../lib/api'
  import { onMount } from 'svelte'
  import { streamSSE } from '../lib/sse'

  let question = ''
  let streaming = false
  let status = ''
  let tokenCount = 0
  let answer = null
  let answerLength = 'detailed' // 'concise' | 'detailed' | 'exhaustive'
  let generatorMode = 'auto' // 'auto' | 'baml' | 'openai' | 'local'
  // initialize from localStorage default if set
  if (typeof localStorage !== 'undefined') {
    const saved = localStorage.getItem('answer_length_default')
    if (saved === 'concise' || saved === 'detailed' || saved === 'exhaustive') {
      answerLength = saved
    }
    const savedGen = localStorage.getItem('ask_generator_mode')
    if (savedGen === 'auto' || savedGen === 'baml' || savedGen === 'openai' || savedGen === 'local') {
      generatorMode = savedGen
    }
  }
  let contextChunks = []
  let chunkMap = new Map()
  let selectedCitation = null
  let selectedSource = null
  let serverInfo = null
  let topicsRoot = null
  let topicPaths = []
  let selectedTopic = ''
  let definitionMode = false
  let showFocusedContext = false
  let focusedContext = []
  let retrievalHits = []
  
  function scrollToCtx(idx) {
    try {
      const el = document.getElementById(`ctx-${idx}`)
      if (el) {
        el.scrollIntoView({ behavior: 'smooth', block: 'center' })
      }
    } catch {}
  }

  function parseAnswerWithCites(txt) {
    const out = []
    if (!txt || typeof txt !== 'string') return out
    const re = /\[cite:\s*(\d+)\s*\]/g
    let last = 0
    let m
    while ((m = re.exec(txt)) !== null) {
      if (m.index > last) out.push({ t: 'text', v: txt.slice(last, m.index) })
      const idx = parseInt(m[1], 10)
      if (!Number.isNaN(idx)) out.push({ t: 'cite', i: idx })
      last = re.lastIndex
    }
    if (last < txt.length) out.push({ t: 'text', v: txt.slice(last) })
    return out
  }

  const flowLabels = {
    baml: 'BAML',
    openai: 'OpenAI',
    local: 'Local summarizer'
  }

  function flowStatusText(status) {
    if (!status) return ''
    if (status === 'success') return 'used'
    if (status === 'skipped') return 'skipped'
    if (status === 'error') return 'failed'
    return status
  }

  function flowErrors(flow) {
    if (!Array.isArray(flow)) return []
    const items = []
    for (const step of flow) {
      if (step?.status === 'error') {
        const label = flowLabels[step.stage] || step.stage || 'Unknown'
        const detail = typeof step.detail === 'string' && step.detail.trim() ? step.detail.trim() : 'Unknown error'
        items.push(`${label}: ${detail}`)
      }
    }
    return items
  }

  function flatten(node) {
    const out = []
    function walk(n) { out.push(n.path); (n.children||[]).forEach(walk) }
    if (node) walk(node)
    return out
  }

  // Advanced overrides
  let useOverrides = false
  let overrideRetrieveK = ''
  let overrideMaxCtx = ''
  let overrideCharBudget = ''
  let overrideTemperature = ''

  // Load saved overrides
  try {
    const savedUse = localStorage.getItem('ask_overrides_enabled')
    useOverrides = savedUse === '1'
    overrideRetrieveK = localStorage.getItem('ask_override_k') || ''
    overrideMaxCtx = localStorage.getItem('ask_override_ctx') || ''
    overrideCharBudget = localStorage.getItem('ask_override_budget') || ''
    overrideTemperature = localStorage.getItem('ask_override_temp') || ''
  } catch {}

  onMount(async () => {
    try {
      serverInfo = await health()
    } catch {}
    try {
      const t = await getTopics()
      topicsRoot = t.root
      topicPaths = flatten(topicsRoot)
    } catch {}
  })

  function getProfileDefaults(length) {
    const p = serverInfo?.answer_profiles
    if (p && p[length]) return p[length]
    // Fallback to client-known defaults
    if (length === 'concise') return { retrieve_k: 8, max_ctx: 6, char_budget: 800, candidate_cap: 20 }
    if (length === 'exhaustive') return { retrieve_k: 20, max_ctx: 16, char_budget: 4000, candidate_cap: 160 }
    return { retrieve_k: 12, max_ctx: 10, char_budget: 2000, candidate_cap: 80 }
  }

  function effectiveParams() {
    const d = getProfileDefaults(answerLength)
    const asInt = (v, fb) => {
      const n = parseInt(v, 10)
      return Number.isFinite(n) && n > 0 ? n : fb
    }
    const asFloat = (v, fb) => {
      const n = parseFloat(v)
      return Number.isFinite(n) ? n : fb
    }
    const eff = {
      k: useOverrides ? asInt(overrideRetrieveK, d.retrieve_k) : d.retrieve_k,
      ctx: useOverrides ? asInt(overrideMaxCtx, d.max_ctx) : d.max_ctx,
      budget: useOverrides ? asInt(overrideCharBudget, d.char_budget) : d.char_budget,
      temp: useOverrides ? asFloat(overrideTemperature, serverInfo?.openai_temperature ?? 0.2) : (serverInfo?.openai_temperature ?? 0.2)
    }
    return eff
  }

  function hintFor(answerLength) {
    const eff = effectiveParams()
    const words = Math.max(50, Math.round((eff.budget || 800) / 6))
    let paras = '1–2'
    if (answerLength === 'concise') paras = '1'
    else if (answerLength === 'detailed') paras = '2–4'
    else if (answerLength === 'exhaustive') paras = '3–6'
    return `~${words} words, ${paras} paragraphs • sources=${eff.k}, passages=${eff.ctx}, creativity=${eff.temp.toFixed(1)}`
  }

  function groupCitations(citations) {
    const byPaper = new Map()
    for (const c of citations) {
      const k = c.paper_id
      if (!byPaper.has(k)) byPaper.set(k, { paper_id: k, pages: new Set(), items: [], first: c })
      const g = byPaper.get(k)
      g.items.push(c)
      if (Array.isArray(c.pages)) c.pages.forEach(p => { if (typeof p === 'number') g.pages.add(p) })
    }
    const groups = []
    for (const g of byPaper.values()) {
      groups.push({ paper_id: g.paper_id, pages: Array.from(g.pages).sort((a,b)=>a-b), count: g.items.length, first: g.first })
    }
    // sort by paper_id for stable display
    groups.sort((a,b)=> (a.paper_id < b.paper_id ? -1 : a.paper_id > b.paper_id ? 1 : 0))
    return groups
  }

  async function loadContext() {
    try {
      const res = await fetch(`${API_BASE}/api/retrieve`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question, k: 16 })
      })
      const json = await res.json()
      contextChunks = json.chunks || []
      chunkMap = new Map(contextChunks.map(ch => [ch.id, ch]))
    } catch (e) {
      contextChunks = []
      chunkMap = new Map()
    }
  }

  async function ask() {
    status = ''
    tokenCount = 0
    answer = null
    // Clear previous focused context and retrieval hits so the view doesn't show stale context
    focusedContext = []
    retrievalHits = []
    selectedCitation = null
    selectedSource = null
    streaming = true
    try {
      // Build payload with optional overrides
      const payload = { question, answer_length: answerLength, definition_mode: definitionMode, show_context: showFocusedContext, generator: generatorMode }
      if (selectedTopic) payload.filters = { topics_any: [selectedTopic] }
      if (useOverrides) {
        const k = parseInt(overrideRetrieveK, 10)
        const ctx = parseInt(overrideMaxCtx, 10)
        const budget = parseInt(overrideCharBudget, 10)
        const temp = parseFloat(overrideTemperature)
        if (!Number.isNaN(k) && k > 0) payload.retrieve_k = k
        if (!Number.isNaN(ctx) && ctx > 0) payload.max_ctx = ctx
        if (!Number.isNaN(budget) && budget > 0) payload.char_budget = budget
        if (!Number.isNaN(temp)) payload.openai_temperature = temp
      }

      await streamSSE(
        `${API_BASE}/api/ask`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload)
        },
        ({ event, data }) => {
          if (event === 'token') {
            tokenCount += String(data).length
          } else if (event === 'stage') {
            status = data.name
          } else if (event === 'context') {
            focusedContext = Array.isArray(data.lines) ? data.lines : []
          } else if (event === 'retrieval_hits') {
            retrievalHits = Array.isArray(data.hits) ? data.hits : []
          } else if (event === 'final') {
            answer = data
          }
        }
      )
      // after final, fetch context to enable clickable citations
      if (answer) {
        await loadContext()
      }
    } catch (e) {
      status = `Error: ${e?.message || e}`
    } finally {
      streaming = false
      tokenCount = 0
    }
  }

  async function loadSources(paper_id) {
    try {
      const res = await fetch(`${API_BASE}/api/papers/${paper_id}/sources`)
      const json = await res.json()
      return json
    } catch (e) {
      return null
    }
  }

  async function selectCitation(c) {
    selectedCitation = c
    selectedSource = await loadSources(c.paper_id)
  }
</script>

<style>
  .row { display:flex; gap:8px; align-items: center; }
  textarea { width: 100%; min-height: 110px; font-size: 18px; line-height: 1.6; padding: 10px; }
  button { padding: 6px 12px; }
  .panel { border: 1px solid #ddd; border-radius: 8px; padding: 12px; background: #fff; }
  .inline-status { font-size: 12px; opacity: 0.8; margin-left: 8px; display:flex; align-items:center; gap:6px; }
  .dot { width:6px; height:6px; background:#2b6cb0; border-radius:50%; animation: blink 1s infinite ease-in-out; }
  @keyframes blink { 0% { opacity: 0.2 } 50% { opacity: 1 } 100% { opacity: 0.2 } }
  .citation { background: #eef; border-radius: 4px; padding: 2px 4px; margin-right:4px; }
  .citation-btn { background:#eef; border:1px solid #cdd; border-radius: 4px; padding: 2px 6px; margin: 0 6px 6px 0; cursor:pointer; }
  .preview { background:#f7faff; border:1px solid #dbe7ff; padding:10px; border-radius:6px; margin-top:8px; white-space: pre-wrap; }
  .actions { display:flex; gap:8px; align-items:center; margin-top:6px; }
  select { padding: 6px; }
  input[type="number"] { width: 100px; padding:6px; }
  input[type="range"] { width: 160px; }
  .link-btn { background: none; border: none; color: #2b6cb0; cursor: pointer; padding: 0; font: inherit; }
  .link-btn:hover { text-decoration: underline; }
  .cite-btn { background:#eef; border:1px solid #cdd; border-radius: 3px; padding: 0 4px; margin: 0 2px; cursor:pointer; font-size: 90%; }
  .cite-sup { border: none; background: none; color: #2b6cb0; cursor: pointer; padding: 0 2px; font-size: 70%; vertical-align: super; line-height: 1; }
  .cite-sup:hover { text-decoration: underline; }
  .split { display: grid; grid-template-columns: 1fr; gap: 12px; }
  .split.show-context { grid-template-columns: 1fr; }
  @media (min-width: 900px) { .split.show-context { grid-template-columns: 1fr 1fr; align-items: start; } }
  .col { min-width: 0; }
  details.adv { margin-top: 6px; }
  .answer { white-space: pre-wrap; font-size: 18px; line-height: 1.7; }
  .flow { display:flex; align-items:center; gap:6px; flex-wrap: wrap; margin-bottom:8px; }
  .flow-item { padding:3px 8px; border-radius:999px; font-size: 13px; border:1px solid #cbd5e0; background:#f7fafc; color:#2d3748; display:flex; align-items:center; gap:4px; }
  .flow-item.success { border-color:#38a169; background:#f0fff4; color:#276749; }
  .flow-item.error { border-color:#e53e3e; background:#fff5f5; color:#c53030; }
  .flow-item.skipped { border-color:#e2e8f0; background:#edf2f7; color:#4a5568; }
  .flow-arrow { color:#a0aec0; font-size:12px; }
  .flow-item .status { font-weight:600; text-transform:capitalize; font-size:12px; }
  .flow-error { background:#fff5f5; border:1px solid #feb2b2; color:#9b2c2c; border-radius:6px; padding:8px 10px; margin-bottom:8px; font-size:14px; }
</style>

<div class="panel">
  <h2>Ask</h2>
  <div class="row">
    <textarea placeholder="Ask about SLMs…" bind:value={question}></textarea>
  </div>
  
</div>
  <div class="row" style="margin-top:8px;">
    <label>Answer length:
      <select bind:value={answerLength} disabled={streaming} on:change={(e) => {
        try { localStorage.setItem('answer_length_default', answerLength) } catch {}
      }}>
        <option value="concise">Concise</option>
        <option value="detailed">Detailed</option>
        <option value="exhaustive">Exhaustive</option>
      </select>
    </label>
    <div class="inline-status" style="margin-left:8px;">{hintFor(answerLength)}</div>
    <button disabled={streaming || !question.trim()} on:click={ask}>{streaming ? 'Working…' : 'Ask'}</button>
    {#if streaming}
      <div class="inline-status"><span class="dot"></span><span>{status || 'processing'}</span></div>
    {/if}
    <label style="margin-left:8px;">Topic:
      <select bind:value={selectedTopic} disabled={streaming}>
        <option value="">All</option>
        {#each topicPaths as t}
          <option value={t}>{t}</option>
        {/each}
      </select>
    </label>
    <label style="margin-left:8px;">Generator:
      <select bind:value={generatorMode} disabled={streaming} on:change={() => { try { localStorage.setItem('ask_generator_mode', generatorMode) } catch {} }}>
        <option value="auto">Auto (BAML → OpenAI → Local)</option>
        <option value="baml">BAML preferred</option>
        <option value="openai">OpenAI preferred</option>
        <option value="local">Local summarizer</option>
      </select>
    </label>
    <label style="margin-left:8px;"><input type="checkbox" bind:checked={definitionMode} disabled={streaming} /> Definition mode</label>
    <label style="margin-left:8px;"><input type="checkbox" bind:checked={showFocusedContext} disabled={streaming} /> Show context</label>
  </div>

  <details class="adv">
    <summary>Advanced overrides</summary>
    <div class="row" style="margin-top:6px; gap:12px; align-items: center;">
      <label><input type="checkbox" bind:checked={useOverrides} on:change={() => { try { localStorage.setItem('ask_overrides_enabled', useOverrides ? '1' : '0') } catch {} }} /> Enable overrides</label>
      <label>Sources to consider: <input title="How many top-matching chunks to retrieve from the index" type="number" bind:value={overrideRetrieveK} min="1" step="1" on:change={() => { try { localStorage.setItem('ask_override_k', overrideRetrieveK) } catch {} }} /></label>
      <label>Passages per answer: <input title="Max retrieved passages provided to the writer" type="number" bind:value={overrideMaxCtx} min="1" step="1" on:change={() => { try { localStorage.setItem('ask_override_ctx', overrideMaxCtx) } catch {} }} /></label>
      <label>Target answer length: <input title="Approximate character budget for the answer" type="number" bind:value={overrideCharBudget} min="100" step="100" on:change={() => { try { localStorage.setItem('ask_override_budget', overrideCharBudget) } catch {} }} /></label>
      <label>Creativity (0=precise, 2=creative): 
        <input type="range" min="0" max="2" step="0.1" bind:value={overrideTemperature} on:change={() => { try { localStorage.setItem('ask_override_temp', overrideTemperature) } catch {} }} />
        <span>{(parseFloat(overrideTemperature) || (serverInfo?.openai_temperature ?? 0.2)).toFixed(1)}</span>
      </label>
    </div>
  </details>

  <div class={'split ' + (showFocusedContext ? 'show-context' : '')} style="margin-top:12px;">
    <div class="col">
      <h3>Answer</h3>
    {#if answer}
      {#if Array.isArray(answer.generation_flow) && answer.generation_flow.length}
        <div class="flow">
          {#each answer.generation_flow as step, i}
            <div class={`flow-item ${step.status || ''}`} title={step.detail || ''}>
              <span>{flowLabels[step.stage] || step.stage}</span>
              {#if step.status}
                <span class="status">{flowStatusText(step.status)}</span>
              {/if}
            </div>
            {#if i < answer.generation_flow.length - 1}
              <span class="flow-arrow">→</span>
            {/if}
          {/each}
        </div>
        {#if flowErrors(answer.generation_flow).length}
          <div class="flow-error">
            <strong>Generation issue:</strong>
            {' '}{flowErrors(answer.generation_flow).join('; ')}
          </div>
        {/if}
      {/if}
      <div class="answer">
        {#each parseAnswerWithCites(answer.text) as part, i}
          {#if part.t === 'text'}
            <span>{part.v}</span>
          {:else}
            <button class="cite-sup" title="Jump to context" on:click={() => { if (!showFocusedContext) showFocusedContext = true; scrollToCtx(part.i) }}>{part.i}</button>
          {/if}
        {/each}
      </div>
      <div style="margin-top:8px;">
        <strong>Citations:</strong>
        {#if (answer.citations || []).length === 0}
          <span>None</span>
        {:else}
          {#key answer.citations}
            {#await Promise.resolve(groupCitations(answer.citations)) then groups}
              <div>
                {#each groups as g}
                  <button class="citation-btn" on:click={() => selectCitation(g.first)} title={g.paper_id}>
                    {g.paper_id}
                    {#if g.pages && g.pages.length>0}
                      • p.{g.pages.join(', ')}
                    {/if}
                    {#if g.count > 1}
                      &nbsp;(+{g.count - 1})
                    {/if}
                  </button>
                {/each}
              </div>
            {/await}
          {/key}
        {/if}
      </div>
      {#if retrievalHits && retrievalHits.length}
        <div style="margin-top:6px;">
          <strong>Evidence index:</strong>
          <div style="margin-top:4px; display:flex; flex-wrap: wrap; gap:6px;">
            {#each retrievalHits as h, i}
              <button
                class="cite-btn"
                title={h.chunk_id}
                on:click={() => {
                  const chunk = chunkMap.get(h.chunk_id)
                  const paper = chunk?.paper_id || h.chunk_id
                  const pages = chunk?.page_start ? [chunk.page_start] : []
                  selectCitation({ paper_id: paper, chunk_id: h.chunk_id, pages })
                }}
              >{`[${i}]`} {chunkMap.get(h.chunk_id)?.paper_id || h.chunk_id}</button>
            {/each}
          </div>
        </div>
      {/if}
      {#if selectedCitation}
        {#if chunkMap.has(selectedCitation.chunk_id)}
          <div class="preview">
            <div style="font-weight:600; margin-bottom:6px;">{selectedCitation.paper_id} — {selectedCitation.chunk_id}</div>
            {chunkMap.get(selectedCitation.chunk_id).text}
            <div class="actions">
              {#if selectedSource}
                {#if selectedSource.external_url}
                  <a href={selectedSource.external_url} target="_blank" rel="noreferrer">Open source</a>
                {:else if selectedSource.files && selectedSource.files['source.pdf']}
                  <a href={`${selectedSource.files['source.pdf']}${(selectedCitation.pages && selectedCitation.pages.length>0) ? `#page=${selectedCitation.pages[0]}` : ''}`} target="_blank" rel="noreferrer">Open PDF</a>
                {:else}
                  {#if selectedSource.files && selectedSource.files['source.md']}
                    <a href={selectedSource.files['source.md']} target="_blank" rel="noreferrer">Open MD</a>
                  {:else if selectedSource.files && selectedSource.files['source.txt']}
                    <a href={selectedSource.files['source.txt']} target="_blank" rel="noreferrer">Open TXT</a>
                  {:else if selectedSource.files && selectedSource.files['source.docx']}
                    <a href={selectedSource.files['source.docx']} target="_blank" rel="noreferrer">Open DOCX</a>
                  {/if}
                {/if}
              {/if}
            </div>
          </div>
          {:else}
            <div class="preview">Loading context…</div>
          {/if}
        {/if}
        <div style="margin-top:8px; opacity:0.8;">Confidence: {Math.round((answer.confidence || 0) * 100)}%</div>
      {:else}
        <em>No answer yet.</em>
      {/if}
    </div>

    {#if showFocusedContext}
      <div class="col" style="margin-top:0;">
        <h3>Focused Context</h3>
        {#if (focusedContext || []).length === 0}
          <div><em>None</em></div>
        {:else}
          {#key focusedContext.join('|') + (retrievalHits.length)}
          {#await Promise.resolve((() => {
            const byIdx = new Map()
            const general = []
            for (const line of focusedContext) {
              const m = /^\[(\d+)\]\s*(.*)$/.exec(line)
              if (!m) { general.push(line); continue }
              const idx = parseInt(m[1], 10)
              const text = m[2]
              if (!byIdx.has(idx)) byIdx.set(idx, [])
              byIdx.get(idx).push(text)
            }
            const grouped = []
            for (const [idx, lines] of byIdx.entries()) {
              const hit = (idx >= 0 && idx < retrievalHits.length) ? retrievalHits[idx] : null
              const chunkId = hit ? hit.chunk_id : null
              const chunk = chunkId && chunkMap ? chunkMap.get(chunkId) : null
              grouped.push({ idx, lines, hit, chunk })
            }
            grouped.sort((a,b)=> a.idx - b.idx)
            return { grouped, general }
          })()) then data}
              {#each data.grouped as g}
                <div class="preview" id={`ctx-${g.idx}`} style="margin-bottom:8px;">
                  <div style="font-weight:600; margin-bottom:4px;">
                    <button class="link-btn" title="Preview this citation" on:click={() => selectCitation({ paper_id: g?.chunk?.paper_id || '', chunk_id: g?.hit?.chunk_id || '', pages: (g?.chunk?.page_start ? [g.chunk.page_start] : []) })}>
                      [{g.idx}] {g?.chunk?.paper_id || g?.hit?.chunk_id || ''}
                    </button>
                  </div>
                  <ul style="margin:0; padding-left: 18px;">
                    {#each g.lines as ln}
                      <li>{ln}</li>
                    {/each}
                  </ul>
                </div>
              {/each}
              {#if (data.general || []).length}
                <div class="preview" style="margin-bottom:8px;">
                  <div style="font-weight:600; margin-bottom:4px;">(Unmapped context)</div>
                  <ul style="margin:0; padding-left: 18px;">
                    {#each data.general as ln}
                      <li>{ln}</li>
                    {/each}
                  </ul>
                </div>
              {/if}
            {/await}
          {/key}
        {/if}
      </div>
    {/if}
  </div>
