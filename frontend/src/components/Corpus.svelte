<script>
  import { retrieve, getTopics } from '../lib/api'

  let query = ''
  let loading = false
  let chunks = []
  let topicsRoot = null
  let topicPaths = []
  let selectedTopic = ''

  function flatten(node) {
    const out = []
    function walk(n) { out.push(n.path); (n.children||[]).forEach(walk) }
    if (node) walk(node)
    return out
  }

  (async () => { try { const t = await getTopics(); topicsRoot = t.root; topicPaths = flatten(topicsRoot) } catch {} })()

  async function run() {
    loading = true
    chunks = []
    try {
      const filters = selectedTopic ? { topics_any: [selectedTopic] } : null
      const res = await retrieve(query, 8, filters)
      chunks = res.chunks || []
    } catch (e) {
      chunks = [{ id: 'err', text: `Error: ${e?.message || e}`, score: 0 }]
    } finally {
      loading = false
    }
  }
</script>

<style>
  .panel { border: 1px solid #ddd; border-radius: 8px; padding: 12px; background: #fff; }
  .row { display:flex; gap:8px; align-items:center; }
  input { flex: 1; padding: 6px; }
  .card { border: 1px solid #eee; border-radius: 8px; padding: 8px; margin-top:8px; }
  .meta { font-size: 12px; opacity: 0.7; }
</style>

<div class="panel">
  <h2>Corpus</h2>
  <div class="row">
    <input placeholder="Search corpus (uses retrieve)" bind:value={query} on:keydown={(e) => e.key==='Enter' && run()} />
    <button on:click={run} disabled={loading || !query.trim()}>{loading ? 'Searching…' : 'Search'}</button>
    <label style="margin-left:8px;">Topic:
      <select bind:value={selectedTopic}>
        <option value="">All</option>
        {#each topicPaths as t}
          <option value={t}>{t}</option>
        {/each}
      </select>
    </label>
  </div>

  {#if chunks.length === 0}
    <div style="margin-top:8px;"><em>No results.</em></div>
  {:else}
    {#each chunks as c}
      <div class="card">
        <div class="meta">{c.paper_id} — {c.section_path} — score: {c.score?.toFixed(3)}</div>
        <div style="white-space:pre-wrap; margin-top:6px;">{c.text}</div>
      </div>
    {/each}
  {/if}
</div>
