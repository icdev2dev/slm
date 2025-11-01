<script>
  import { health, API_BASE, getTopics, saveTopics } from '../lib/api'

  let info = null
  let loading = true
  let error = ''
  let reindexing = false
  let reindexMsg = ''
  let reindexStatus = null
  let timer = null
  let topicsMsg = ''
  let settingsTab = 'system' // 'system' | 'topics'

  // Topics management state
  let topicsRoot = null
  let topicPaths = ''
  let topicsError = ''
  let defaultAnswerLength = 'detailed'
  // Client defaults for advanced overrides (persist in localStorage)
  let defaultK = ''
  let defaultCtx = ''
  let defaultBudget = ''
  let defaultTemp = ''
  // Appearance
  let uiTextSize = 'normal' // 'normal' | 'comfort'

  function loadDefaultsFromStorage() {
    try {
      const saved = localStorage.getItem('answer_length_default')
      if (saved === 'concise' || saved === 'detailed' || saved === 'exhaustive') {
        defaultAnswerLength = saved
      }
      defaultK = localStorage.getItem('ask_override_k') || ''
      defaultCtx = localStorage.getItem('ask_override_ctx') || ''
      defaultBudget = localStorage.getItem('ask_override_budget') || ''
      defaultTemp = localStorage.getItem('ask_override_temp') || ''
      const sizeSaved = localStorage.getItem('ui_text_size')
      if (sizeSaved === 'comfort' || sizeSaved === 'normal') uiTextSize = sizeSaved
    } catch {}
  }

  async function load() {
    loading = true
    error = ''
    try {
      info = await health()
      // If no local preference, seed from server default
      if (defaultAnswerLength === 'detailed') {
        const srv = (info?.answer_default_length || '').toLowerCase()
        if (srv === 'concise' || srv === 'detailed' || srv === 'exhaustive') {
          defaultAnswerLength = srv
        }
      }
    } catch (e) {
      error = e?.message || String(e)
    } finally {
      loading = false
    }
  }

  loadDefaultsFromStorage()
  load()

  async function reindexAll() {
    reindexing = true
    reindexMsg = ''
    try {
      const res = await fetch(`${API_BASE}/api/reindex`, { method: 'POST' })
      const json = await res.json()
      reindexMsg = json.status || 'started'
      // begin polling status
      startPolling()
    } catch (e) {
      reindexMsg = `Failed: ${e?.message || e}`
    } finally {
      reindexing = false
    }
  }

  async function fetchStatus() {
    try {
      const res = await fetch(`${API_BASE}/api/reindex/status`)
      reindexStatus = await res.json()
      if (!reindexStatus.running) {
        stopPolling()
      }
    } catch (e) {
      // ignore transient errors
    }
  }

  function startPolling() {
    stopPolling()
    fetchStatus()
    timer = setInterval(fetchStatus, 2000)
  }

  function stopPolling() {
    if (timer) {
      clearInterval(timer)
      timer = null
    }
  }

  // load status initially
  startPolling()

  function flatten(node) {
    const out = []
    function walk(n) { out.push(n.path); (n.children||[]).forEach(walk) }
    if (node) walk(node)
    return out
  }

  async function loadTopicsTree() {
    try {
      const t = await getTopics()
      topicsRoot = t.root
      const paths = flatten(topicsRoot)
      topicPaths = paths.join('\n')
      topicsError = ''
    } catch (e) {
      topicsError = e?.message || String(e)
    }
  }

  function buildTreeFromPaths(paths) {
    const root = { id: 'root', name: 'Root', path: '', children: [] }
    function ensureChild(parent, name) {
      const path = parent.path ? `${parent.path}/${name}` : name
      let ch = parent.children.find(c => c.name === name)
      if (!ch) {
        ch = { id: name.toLowerCase().replace(/[^a-z0-9]+/g,'-'), name, path, children: [] }
        parent.children.push(ch)
      }
      return ch
    }
    for (const raw of paths) {
      const p = (raw || '').trim().replace(/^\/+|\/+$/g,'')
      if (!p) continue
      const parts = p.split('/')
      let cur = root
      for (const part of parts) {
        cur = ensureChild(cur, part)
      }
    }
    // If single top-level child should be the canonical root (e.g., AI), return that child
    if (root.children.length === 1) return root.children[0]
    return root
  }

  async function saveTopicsTree() {
    try {
      const paths = topicPaths.split('\n').map(s => s.trim()).filter(Boolean)
      const tree = buildTreeFromPaths(paths)
      const res = await saveTopics(tree)
      topicsMsg = res.ok ? 'Saved topics hierarchy' : 'Failed to save'
    } catch (e) {
      topicsMsg = e?.message || String(e)
    }
  }
</script>

<style>
  .panel { border: 1px solid #ddd; border-radius: 8px; padding: 12px; background: #fff; }
  code { background:#f7f7f7; padding:2px 4px; border-radius:4px; }
  input[type="range"] { width: 200px; }
  .subtabs { display:flex; gap:8px; align-items:center; margin-bottom: 10px; }
  .tab-btn { padding: 8px 12px; border:1px solid #ddd; border-radius: 6px; background:#fafafa; cursor:pointer; font-size: 16px; }
  .tab-btn.active { background:#eef; border-color:#aac; font-weight:600; box-shadow: inset 0 -2px 0 #aac; }
</style>

<div class="panel">
  <div class="subtabs">
    <button class={`tab-btn ${settingsTab==='system'?'active':''}`} on:click={() => { settingsTab='system' }}>System</button>
    <button class={`tab-btn ${settingsTab==='topics'?'active':''}`} on:click={() => { settingsTab='topics'; loadTopicsTree() }}>Topics</button>
  </div>

  {#if settingsTab === 'system'}
    {#if loading}
      <div>Loading…</div>
    {:else if error}
      <div style="color:#a00;">Error: {error}</div>
    {:else}
      <div>
        <div>Embedder: <code>{info.embedder_model}</code> on <code>{info.embedder_device}</code> ({info.embedder_dim}d)</div>
        <div>LanceDB dir: <code>{info.lancedb_dir}</code></div>
        <div>Frontend origin (CORS): <code>{info.frontend_origin}</code></div>
        <div>SSE heartbeat: <code>{info.sse_heartbeat_ms}</code> ms</div>
      </div>
    {/if}

    <div style="margin-top:12px;">
      <button on:click={load}>Refresh</button>
      <button style="margin-left:8px;" on:click={reindexAll} disabled={reindexing}>{reindexing ? 'Reindexing…' : 'Reindex all'}</button>
      {#if reindexMsg}
        <div style="margin-top:6px;">{reindexMsg}</div>
      {/if}
      <div style="margin-top:10px;">
        <button on:click={async () => { try { const res = await fetch(`${API_BASE}/api/topics/rebuild_profiles`, { method: 'POST' }); const json = await res.json(); topicsMsg = json.ok ? `Built profiles for ${json.topics} topics` : 'Failed'; } catch(e){ topicsMsg = e?.message || String(e) } }}>
          Rebuild topic profiles
        </button>
        {#if topicsMsg}
          <div style="margin-top:6px;">{topicsMsg}</div>
        {/if}
      </div>
    </div>

    <div style="margin-top:12px;">
      <h3>Appearance</h3>
      <div class="row" style="align-items:center; gap:8px;">
        <label>Text size:</label>
        <select bind:value={uiTextSize} on:change={() => {
          try { localStorage.setItem('ui_text_size', uiTextSize) } catch {}
          const html = document.documentElement
          if (uiTextSize === 'comfort') html.classList.add('comfort')
          else html.classList.remove('comfort')
        }}>
          <option value="normal">Normal</option>
          <option value="comfort">Comfort (Large)</option>
        </select>
      </div>
    </div>

    <div style="margin-top:12px;">
      <h3>Answer Preferences</h3>
      <div class="row" style="align-items:center; gap:8px;">
        <label>Default answer length:</label>
        <select bind:value={defaultAnswerLength} on:change={() => {
          try { localStorage.setItem('answer_length_default', defaultAnswerLength) } catch {}
        }}>
          <option value="concise">Concise</option>
          <option value="detailed">Detailed</option>
          <option value="exhaustive">Exhaustive</option>
        </select>
      </div>
      {#if info?.answer_profiles}
        <div style="margin-top:8px; font-size:13px; opacity:0.8;">
          Server profiles: concise k={info.answer_profiles.concise.retrieve_k}, detailed k={info.answer_profiles.detailed.retrieve_k}, exhaustive k={info.answer_profiles.exhaustive.retrieve_k}
        </div>
      {/if}
      <div style="margin-top:10px;">
        <div style="font-weight:600; margin-bottom:6px;">Client default overrides (used when you enable overrides in Ask)</div>
        <div class="row" style="gap:12px; align-items:center; flex-wrap: wrap;">
          <label>Sources to consider: <input title="How many top-matching chunks to retrieve from the index" type="number" bind:value={defaultK} min="1" step="1" on:change={() => { try { localStorage.setItem('ask_override_k', defaultK) } catch {} }} /></label>
          <label>Passages per answer: <input title="Max retrieved passages provided to the writer" type="number" bind:value={defaultCtx} min="1" step="1" on:change={() => { try { localStorage.setItem('ask_override_ctx', defaultCtx) } catch {} }} /></label>
          <label>Target answer length: <input title="Approximate character budget for the answer" type="number" bind:value={defaultBudget} min="100" step="100" on:change={() => { try { localStorage.setItem('ask_override_budget', defaultBudget) } catch {} }} /></label>
          <label>Creativity (0=precise, 2=creative): 
            <input type="range" min="0" max="2" step="0.1" bind:value={defaultTemp} on:change={() => { try { localStorage.setItem('ask_override_temp', defaultTemp) } catch {} }} />
            <span>{(parseFloat(defaultTemp) || (info?.openai_temperature ?? 0.2)).toFixed(1)}</span>
          </label>
        </div>
        <div style="margin-top:6px; font-size:12px; opacity:0.8;">Leave blank to use server defaults per answer length.</div>
      </div>
    </div>

    <div style="margin-top:12px;">
      <h3>Reindex Status</h3>
      {#if reindexStatus}
        <div>Status: {reindexStatus.message} {reindexStatus.running ? '(running)' : '(idle)'}</div>
        <div>Started: {reindexStatus.started_at}</div>
        <div>Finished: {reindexStatus.finished_at}</div>
        <div>Papers: {reindexStatus.papers} • Pages: {reindexStatus.pages} • Chunks: {reindexStatus.chunks}</div>
        {#if reindexStatus.current_paper_id}
          <div>Current paper: {reindexStatus.current_paper_id}</div>
        {/if}
        {#if reindexStatus.error}
          <div style="color:#a00;">Error: {reindexStatus.error}</div>
        {/if}
      {:else}
        <div>No status yet.</div>
      {/if}
    </div>

  {:else if settingsTab === 'topics'}
    <div style="margin-top:8px;">
      <div style="font-weight:600; margin-bottom:6px;">Edit topic hierarchy</div>
      <div style="font-size:12px; opacity:0.8; margin-bottom:8px;">One path per line. Use slashes for hierarchy, e.g. AI/Language Models/SLMs.</div>
      <textarea style="width:100%; min-height:180px;" bind:value={topicPaths}></textarea>
      <div style="margin-top:8px; display:flex; gap:8px; align-items:center;">
        <button on:click={loadTopicsTree}>Load current</button>
        <button on:click={saveTopicsTree}>Save</button>
        <button on:click={async ()=>{ try { const r = await fetch(`${API_BASE}/api/topics/rebuild_profiles`, { method: 'POST' }); await r.json(); topicsMsg = 'Rebuilt profiles'; } catch(e){ topicsMsg = e?.message || String(e) } }}>Rebuild profiles</button>
        {#if topicsMsg}
          <div style="margin-left:8px;">{topicsMsg}</div>
        {/if}
      </div>
      {#if topicsError}
        <div style="color:#a00; margin-top:6px;">{topicsError}</div>
      {/if}
    </div>
  {/if}
</div>
