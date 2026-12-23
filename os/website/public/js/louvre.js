(function(){
  // Copy buttons for SHA-256 verification commands (with execCommand fallback)
  async function copyText(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      try { await navigator.clipboard.writeText(text); return true; } catch {}
    }
    const ta = document.createElement('textarea');
    ta.value = text;
    ta.setAttribute('readonly', '');
    ta.className = 'skip';
    document.body.appendChild(ta);
    ta.select();
    let ok = false;
    try { ok = document.execCommand('copy'); } catch {}
    ta.remove();
    return ok;
  }
  document.querySelectorAll('.chk-copy').forEach(btn => {
    btn.addEventListener('click', async () => {
      const code = btn.closest('.chk-cmd')?.querySelector('code')?.textContent?.trim() || '';
      if (!code || !(await copyText(code))) return;
      btn.textContent = 'Copied!';
      btn.classList.add('done');
      setTimeout(() => { btn.textContent = 'Copy'; btn.classList.remove('done'); }, 1800);
    });
  });
})();
