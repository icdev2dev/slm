<script>
  import { API_BASE, getTopics, setPaperTopics, setPaperTopicsStructured, autoTagPaper } from '../lib/api'
  import { onMount } from 'svelte'
  import Confirm from './Confirm.svelte'

  let papers = []
  let loading = true
  let message = ''
  let confirmOpen = false
  let confirmTitle = ''
  let confirmMsg = ''
  let confirmAction = null

  let topicsRoot = null
  let topicPaths = []
  let editing = new Map() // paper_id -> { input, saving, msg }
  let selected = new Set()
  let bulkPrimary = ''
  let selectedTopicFilter = ''
  let sortBy = 'paper_id'
  let sortAsc = true

  function flatten(node) {
    const out = []
    function walk(n) { out.push(n.path); (n.children||[]).forEach(walk) }
    if (node) walk(node)
    return out
  }

  async function loadPapers() {
    loading = true
    try {
      const res = await fetch(`${API_BASE}/api/papers`)
      const json = await res.json()
      papers = json.papers || []
    } catch (e) {
      papers = []
    } finally {
      loading = false
    }
  }

  onMount(async () => {
    await loadPapers()
    try {
      const t = await getTopics()
      topicsRoot = t.root
      topicPaths = flatten(topicsRoot)
    } catch {}
  })

  function startEdit(p) {
    const current = (p.topics || []).join(', ')
    editing.set(p.paper_id, { input: current, saving: false, msg: '' })
    editing = new Map(editing)
  }

  async function saveTopics(p) {
    const st = editing.get(p.paper_id)
    if (!st) return
    st.saving = true; st.msg = ''
    editing = new Map(editing)
    try {
      const list = (st.input || '').split(',').map(s => s.trim()).filter(Boolean)
      const res = await setPaperTopics(p.paper_id, list)
      st.msg = res.ok === false ? (res.error || 'failed') : 'Saved (reindex to apply)'
      await loadPapers()
    } catch (e) {
      st.msg = e?.message || String(e)
    } finally {
      st.saving = false
      editing = new Map(editing)
    }
  }

  async function suggestTopics(p) {
    const st = editing.get(p.paper_id) || { input: '', saving: false, msg: '' }
    st.saving = true; st.msg = ''
    editing.set(p.paper_id, st)
    editing = new Map(editing)
    try {
      const res = await autoTagPaper(p.paper_id)
      st.input = (res.topics || []).join(', ')
      st.msg = 'Suggested; click Save to persist'
    } catch (e) {
      st.msg = e?.message || String(e)
    } finally {
      st.saving = false
      editing = new Map(editing)
    }
  }

  function askConfirm(title, msg, action) {
    confirmTitle = title
    confirmMsg = msg
    confirmAction = async () => {
      try {
        await action()
        await loadPapers()
      } catch (e) {
        message = e?.message || String(e)
      }
    }
    confirmOpen = true
  }

  function isSelected(id) { return selected.has(id) }
  function toggleOne(id, checked) {
    if (checked) selected.add(id); else selected.delete(id)
    selected = new Set(selected)
  }
  function toggleAll(checked) {
    if (checked) {
      const all = new Set(papers.map(p => p.paper_id))
      selected = all
    } else {
      selected = new Set()
    }
  }

  async function bulkSetPrimaryTopic() {
    const prim = (bulkPrimary || '').trim()
    if (!prim) { message = 'Select a primary topic first'; return }
    const ids = Array.from(selected)
    for (const id of ids) {
      const p = papers.find(x => x.paper_id === id)
      const secs = (p?.topics || []).filter(t => t !== prim)
      try { await setPaperTopicsStructured(id, prim, secs) } catch {}
    }
    message = `Set primary=${prim} for ${ids.length} item(s). Run Reindex to apply.`
    await loadPapers()
  }

  function filteredAndSortedPapers() {
    let arr = papers.slice()
    if (selectedTopicFilter) {
      const want = selectedTopicFilter
      arr = arr.filter(p => (p.topics || []).some(t => t === want || t.startsWith(want + '/'))) 
    }
    arr.sort((a,b)=>{
      const dir = sortAsc ? 1 : -1
      if (sortBy === 'paper_id') return dir * (a.paper_id < b.paper_id ? -1 : a.paper_id > b.paper_id ? 1 : 0)
      if (sortBy === 'indexed') return dir * ((a.indexed?1:0) - (b.indexed?1:0))
      if (sortBy === 'ingested') return dir * ((a.ingested?1:0) - (b.ingested?1:0))
      return 0
    })
    return arr
  }

  async function reindexOne(p) {
    try {
      await fetch(`${API_BASE}/api/papers/${p.paper_id}/reindex`, { method: 'POST' })
      await waitForReindex([p.paper_id])
    } catch {}
  }

  async function bulkSuggestTopics() {
    const ids = Array.from(selected)
    for (const id of ids) {
      try { await autoTagPaper(id) } catch {}
    }
    message = `Suggested topics for ${ids.length} item(s). Review and reindex to apply.`
    await loadPapers()
  }

  async function bulkReindex() {
    const ids = Array.from(selected)
    for (const id of ids) {
      try { await fetch(`${API_BASE}/api/papers/${id}/reindex`, { method: 'POST' }) } catch {}
    }
    await waitForReindex(ids)
  }

  async function waitForReindex(ids) {
    async function check(id) {
      try {
        const r = await fetch(`${API_BASE}/api/papers/${id}/reindex/status`)
        const j = await r.json()
        return !j.running
      } catch { return false }
    }
    const deadline = Date.now() + 60_000
    const pending = new Set(ids)
    while (pending.size && Date.now() < deadline) {
      for (const id of Array.from(pending)) {
        if (await check(id)) pending.delete(id)
      }
      if (!pending.size) break
      await new Promise(res => setTimeout(res, 1000))
    }
    message = pending.size ? `Reindex triggered; ${pending.size} item(s) still running.` : `Reindex complete for ${ids.length} item(s).`
    await loadPapers()
  }
</script>

<style>
  .panel { border: 1px solid #ddd; border-radius: 8px; padding: 12px; background: #fff; width: 100%; box-sizing: border-box; overflow: hidden; }
  .row { display:flex; gap:8px; align-items:center; }
  .table-wrap { width: 100%; overflow-x: auto; }
  table { width:100%; border-collapse: collapse; margin-top:8px; }
  th, td { text-align:left; border-bottom: 1px solid #eee; padding: 6px; font-size: 14px; word-break: break-word; }
  .badge { display:inline-block; padding:2px 6px; border-radius: 10px; border:1px solid #ccd; margin:0 4px 4px 0; background:#f6f8ff; }
  .badge.primary { background:#e8f0ff; border-color:#aac; font-weight:600; }
</style>

<div class="panel">
  <div class="row" style="margin-bottom:6px;">
    <button on:click={() => askConfirm(
      'Delete ALL indices?',
      'This will remove all vectors from the index for every item. Uploaded files remain. Continue?',
      async () => { await fetch(`${API_BASE}/api/papers/index`, { method: 'DELETE' }) }
    )}>Delete All Indices</button>
    <button on:click={() => askConfirm(
      'Delete ALL content?',
      'This will permanently delete all uploaded content and indices. This cannot be undone. Continue?',
      async () => { await fetch(`${API_BASE}/api/papers`, { method: 'DELETE' }) }
    )} style="margin-left:8px; background:#700; color:#fff;">Delete All Content</button>
    <div style="margin-left:auto; display:flex; gap:8px; align-items:center;">
      <label>Filter by topic:</label>
      <select bind:value={selectedTopicFilter}>
        <option value="">(all)</option>
        {#each topicPaths as t}<option value={t}>{t}</option>{/each}
      </select>
      <label>Sort by:</label>
      <select bind:value={sortBy}>
        <option value="paper_id">Paper</option>
        <option value="indexed">Indexed</option>
        <option value="ingested">Ingested</option>
      </select>
      <label><input type="checkbox" bind:checked={sortAsc} /> Asc</label>
      <label>Set primary for selected:</label>
      <select bind:value={bulkPrimary}>
        <option value="">(choose)</option>
        {#each topicPaths as t}<option value={t}>{t}</option>{/each}
      </select>
      <button on:click={bulkSetPrimaryTopic} disabled={!selected.size}>Apply</button>
      <button on:click={bulkSuggestTopics} disabled={!selected.size}>Suggest</button>
      <button on:click={bulkReindex} disabled={!selected.size}>Reindex selected</button>
      <button on:click={() => askConfirm('Reindex all?', 'Rebuild the index to apply topic changes to search.', async () => { await fetch(`${API_BASE}/api/reindex`, { method: 'POST' }) })}>Reindex all</button>
    </div>
  </div>
  {#if message}
    <div style="margin:6px 0;">{message}</div>
  {/if}
  {#if loading}
    <div>Loading…</div>
  {:else if papers.length === 0}
    <div><em>No papers yet.</em></div>
  {:else}
    <div class="table-wrap">
    <table>
      <thead>
        <tr><th><input type="checkbox" on:change={(e)=>toggleAll(e.target.checked)} /></th><th>Paper ID</th><th>PDF</th><th>MD</th><th>TXT</th><th>DOCX</th><th>URL</th><th>Indexed</th><th>Ingested</th><th>Topics</th><th>Actions</th></tr>
      </thead>
      <tbody>
        {#each filteredAndSortedPapers() as p}
          <tr>
            <td><input type="checkbox" checked={isSelected(p.paper_id)} on:change={(e)=>toggleOne(p.paper_id, e.target.checked)} /></td>
            <td>{p.paper_id}</td>
            <td>{p.has_pdf ? 'yes' : 'no'}</td>
            <td>{p.has_md ? 'yes' : 'no'}</td>
            <td>{p.has_txt ? 'yes' : 'no'}</td>
            <td>{p.has_docx ? 'yes' : 'no'}</td>
            <td>{p.has_url ? 'yes' : 'no'}</td>
            <td>{p.indexed ? 'yes' : 'no'}</td>
            <td>{p.ingested ? 'yes' : 'no'}</td>
            <td>
              {#if editing.has(p.paper_id)}
                {#key p.paper_id}
                  <div>
                    <input
                      list="topics-list"
                      placeholder="AI/Language Models/SLMs, …"
                      value={editing.get(p.paper_id).input}
                      on:input={(e) => {
                        const st = editing.get(p.paper_id);
                        if (st) { st.input = e.target.value; editing = new Map(editing); }
                      }}
                      style="width:260px;"
                    />
                    <datalist id="topics-list">
                      {#each topicPaths as t}<option value={t}>{t}</option>{/each}
                    </datalist>
                    <div style="margin-top:4px; display:flex; gap:6px;">
                      <button on:click={() => saveTopics(p)} disabled={editing.get(p.paper_id).saving}>Save</button>
                      <button on:click={() => suggestTopics(p)} disabled={editing.get(p.paper_id).saving}>Suggest</button>
                      <button on:click={() => { editing.delete(p.paper_id); editing = new Map(editing) }}>Cancel</button>
                    </div>
                    {#if editing.get(p.paper_id).msg}
                      <div style="font-size:12px; opacity:0.8;">{editing.get(p.paper_id).msg}</div>
                    {/if}
                  </div>
                {/key}
              {:else}
                {#if (p.topics || []).length > 0}
                  {#key p.paper_id + '-topics'}
                    <div>
                      <span class="badge primary">{p.topics[0]}</span>
                      {#each p.topics.slice(1) as t}
                        <span class="badge">{t}</span>
                      {/each}
                    </div>
                  {/key}
                {:else}
                  <div>—</div>
                {/if}
                <button on:click={() => startEdit(p)} style="margin-top:4px;">Edit</button>
              {/if}
            </td>
            <td>
              <button on:click={() => askConfirm(
                `Delete index for ${p.paper_id}?`,
                `Remove index entries for ${p.paper_id}. Files will remain.`,
                async () => { await fetch(`${API_BASE}/api/papers/${p.paper_id}/index`, { method: 'DELETE' }) }
              )}>Delete Index</button>
              <button style="margin-left:6px;" on:click={() => askConfirm(
                `Delete content for ${p.paper_id}?`,
                'This removes files and index for this item. This cannot be undone.',
                async () => { await fetch(`${API_BASE}/api/papers/${p.paper_id}`, { method: 'DELETE' }) }
              )}>Delete Content</button>
            </td>
          </tr>
        {/each}
      </tbody>
    </table>
    </div>
  {/if}
</div>

<Confirm
  bind:open={confirmOpen}
  {confirmTitle}
  title={confirmTitle}
  message={confirmMsg}
  confirmText="Confirm"
  cancelText="Cancel"
  onConfirm={async () => { confirmOpen = false; if (confirmAction) { await confirmAction(); } }}
  onCancel={() => { confirmOpen = false }}
/>
