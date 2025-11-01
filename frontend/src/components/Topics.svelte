<script>
  import { API_BASE } from '../lib/api'
  import { onMount } from 'svelte'

  let profiles = {}
  let loading = true
  let error = ''
  let articlesTotal = 0

  async function load() {
    loading = true
    error = ''
    try {
      const res = await fetch(`${API_BASE}/api/topics/profiles`)
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      profiles = await res.json()
      // Fetch total number of articles for the panel header
      try {
        const pr = await fetch(`${API_BASE}/api/papers`)
        const pj = await pr.json()
        articlesTotal = Array.isArray(pj.papers) ? pj.papers.length : 0
      } catch {}
    } catch (e) {
      error = e?.message || String(e)
      profiles = {}
    } finally {
      loading = false
    }
  }

  onMount(load)
</script>

<style>
  .panel { border: 1px solid #ddd; border-radius: 8px; padding: 12px; background: #fff; }
  table { width:100%; border-collapse: collapse; margin-top:8px; }
  th, td { text-align:left; border-bottom: 1px solid #eee; padding: 6px; font-size: 14px; vertical-align: top; }
  .kw { background:#eef; border-radius: 4px; padding: 2px 4px; margin: 0 4px 4px 0; display:inline-block; }
  .cousin { background:#f6f6ff; border:1px solid #dde; border-radius: 4px; padding: 2px 4px; margin: 0 4px 4px 0; display:inline-block; }
  .row { display:flex; gap:8px; align-items:center; }
</style>

<div class="panel">
  <div class="row">
    <button on:click={load}>Refresh</button>
    <a style="margin-left:8px;" href="#" on:click={async (e)=>{ e.preventDefault(); try{ const res = await fetch(`${API_BASE}/api/topics/rebuild_profiles`, { method: 'POST' }); await res.json(); await load(); } catch{}}}>Rebuild profiles</a>
    <div style="margin-left:auto;">Articles: {articlesTotal}</div>
  </div>
  {#if loading}
    <div>Loading…</div>
  {:else if error}
    <div style="color:#a00;">Error: {error}</div>
  {:else}
    <table>
      <thead>
        <tr>
          <th>Topic</th>
          <th>Articles</th>
          <th>Chunks</th>
          <th>Keywords</th>
          <th>Cousins</th>
        </tr>
      </thead>
      <tbody>
        {#each Object.keys(profiles).sort() as path}
          <tr>
            <td>{path}</td>
            <td>{profiles[path].papers ?? 0}</td>
            <td>{profiles[path].count}</td>
            <td>
              {#each (profiles[path].keywords || []) as kw}
                <span class="kw">{kw}</span>
              {/each}
            </td>
            <td>
              {#each (profiles[path].cousins || []) as c}
                <span class="cousin" title={`sim=${c.sim}`}>{c.path}</span>
              {/each}
            </td>
          </tr>
        {/each}
      </tbody>
    </table>
  {/if}
</div>
