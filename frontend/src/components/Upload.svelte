<script>
  import { API_BASE, getTopics } from '../lib/api'
  import { onMount } from 'svelte'

  let file
  let url = ''
  let uploading = false
  let message = ''
  
  // Topics UI state
  let topicsRoot = null
  let topicPaths = []
  let primaryTopic = ''
  let secondaryTopicsInput = ''
  onMount(async () => {
    try {
      const t = await getTopics()
      topicsRoot = t.root
      topicPaths = flatten(topicsRoot)
    } catch {}
  })
  function flatten(node) {
    const out = []
    function walk(n) { out.push(n.path); (n.children||[]).forEach(walk) }
    if (node) walk(node)
    return out
  }

  

  async function upload() {
    if (!file) return
    uploading = true
    message = ''
    const form = new FormData()
    form.append('file', file)
    if (primaryTopic && primaryTopic.trim()) form.append('primary_topic', primaryTopic.trim())
    if (secondaryTopicsInput && secondaryTopicsInput.trim()) form.append('secondary_topics', secondaryTopicsInput.trim())
    try {
      const res = await fetch(`${API_BASE}/api/papers/upload`, { method: 'POST', body: form })
      const json = await res.json()
      message = `Uploaded ${json.paper_id}. Ingestion started.`
      // suggest next step
      
    } catch (e) {
      message = `Upload failed: ${e?.message || e}`
    } finally {
      uploading = false
    }
  }

  async function ingestUrl() {
    const u = (url || '').trim()
    if (!u) return
    uploading = true
    message = ''
    try {
      const payload = { url: u }
      if (primaryTopic && primaryTopic.trim()) payload.primary_topic = primaryTopic.trim()
      if (secondaryTopicsInput && secondaryTopicsInput.trim()) payload.secondary_topics = secondaryTopicsInput.split(',').map(s => s.trim()).filter(Boolean)
      const res = await fetch(`${API_BASE}/api/papers/ingest_url`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      })
      const json = await res.json()
      if (json.error) throw new Error(json.error)
      message = `Queued link ${json.url} as ${json.paper_id}. Ingestion started.`
      url = ''
      
    } catch (e) {
      message = `Link ingest failed: ${e?.message || e}`
    } finally {
      uploading = false
    }
  }

  
</script>

<style>
  .panel { border: 1px solid #ddd; border-radius: 8px; padding: 12px; background: #fff; }
  .row { display:flex; gap:8px; align-items:center; }
  table { width:100%; border-collapse: collapse; margin-top:8px; }
  th, td { text-align:left; border-bottom: 1px solid #eee; padding: 6px; font-size: 14px; }
</style>

<div class="panel">
  <h2>Upload Document</h2>
  <div class="row" style="margin-bottom:6px; gap:12px;">
    <label>Primary topic:
      <select bind:value={primaryTopic}>
        <option value="">(none)</option>
        {#each topicPaths as t}<option value={t}>{t}</option>{/each}
      </select>
    </label>
    <label>Additional topics:
      <input list="topics-list" placeholder="AI/Language Models/LLMs, AI/Agents" bind:value={secondaryTopicsInput} />
      <datalist id="topics-list">
        {#each topicPaths as t}<option value={t}>{t}</option>{/each}
      </datalist>
    </label>
  </div>
  <div class="row">
    <input type="file" accept="application/pdf,text/markdown,text/plain,application/vnd.openxmlformats-officedocument.wordprocessingml.document" on:change={(e) => (file = e.target.files?.[0])} />
    <button on:click={upload} disabled={uploading || !file}>{uploading ? 'Uploading…' : 'Upload'}</button>
  </div>
  {#if message}
    <div style="margin-top:8px;">{message}</div>
  {/if}

  <h3 style="margin-top:16px;">Ingest Link</h3>
  <div class="row">
    <input style="flex:1;" placeholder="https://example.com/article" bind:value={url} />
    <button on:click={ingestUrl} disabled={uploading || !url.trim()}>Ingest</button>
  </div>

  <div style="margin-top:16px; font-size: 13px; opacity:0.8;">After uploading or ingesting a link, switch to the Library tab to manage topics and items.</div>
</div>
