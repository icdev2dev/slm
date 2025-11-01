<script>
  import Ask from './components/Ask.svelte'
  import Settings from './components/Settings.svelte'
  import Library from './components/Library.svelte'
  import Topics from './components/Topics.svelte'
  import Upload from './components/Upload.svelte'
  import { onMount } from 'svelte'

  let tab = 'ask'

  const tabs = [
    { id: 'ask', label: 'Ask' },
    { id: 'library', label: 'Library' },
    { id: 'topics', label: 'Topics' },
    { id: 'upload', label: 'Upload' },
    { id: 'settings', label: 'Settings' }
  ]

  function applyTextSize(size) {
    const html = document.documentElement
    if (size === 'comfort' || size === 'large') html.classList.add('comfort')
    else html.classList.remove('comfort')
  }

  onMount(() => {
    try {
      const saved = localStorage.getItem('ui_text_size') || 'normal'
      applyTextSize(saved)
    } catch {}
  })
</script>

<style>
  :root { font-family: system-ui, sans-serif; }
  :global(html) { font-size: 16px; }
  :global(html.comfort) { font-size: 18px; }
  header { display:flex; gap:12px; align-items:center; padding: 10px 12px; border-bottom: 1px solid #ddd; }
  .tabs { display:flex; gap:8px; }
  .tab { padding: 6px 10px; border-radius: 6px; cursor:pointer; border: 1px solid #ddd; background:#fafafa; }
  .tab.active { background: #eef; border-color:#aac; }
  main { padding: 16px; max-width: 100%; margin: 0; }
</style>

<header>
  <h1 style="margin:0; font-size: 18px;">AI Advisor</h1>
  <nav class="tabs">
    {#each tabs as t}
      <div class="tab {tab === t.id ? 'active' : ''}" on:click={() => (tab = t.id)}>{t.label}</div>
    {/each}
  </nav>
  <div style="margin-left:auto; opacity:0.6">Local-first RAG with citations</div>
  
</header>

<main>
  {#if tab === 'ask'}
    <Ask />
  {:else if tab === 'library'}
    <Library />
  {:else if tab === 'topics'}
    <Topics />
  {:else if tab === 'upload'}
    <Upload />
  {:else if tab === 'settings'}
    <Settings />
  {/if}
</main>
