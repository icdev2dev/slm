<script>
  export let open = false
  export let title = 'Confirm'
  export let message = ''
  export let confirmText = 'Confirm'
  export let cancelText = 'Cancel'
  export let onConfirm = () => {}
  export let onCancel = () => {}

  function close() {
    open = false
    onCancel && onCancel()
  }
</script>

<style>
  .backdrop { position:fixed; inset:0; background: rgba(0,0,0,0.35); display:flex; align-items:center; justify-content:center; }
  .modal { background:#fff; border-radius:8px; padding:16px; width:min(520px, 92%); box-shadow: 0 10px 24px rgba(0,0,0,0.2); }
  .title { font-weight:600; font-size:16px; margin-bottom:8px; }
  .row { display:flex; gap:8px; justify-content:flex-end; margin-top:12px; }
  button { padding:6px 12px; }
</style>

{#if open}
  <div class="backdrop" on:click={close}>
    <div class="modal" on:click|stopPropagation>
      <div class="title">{title}</div>
      <div style="white-space:pre-wrap;">{message}</div>
      <div class="row">
        <button on:click={close}>{cancelText}</button>
        <button on:click={() => { open = false; onConfirm && onConfirm(); }} style="background:#c00; color:#fff;">{confirmText}</button>
      </div>
    </div>
  </div>
{/if}

