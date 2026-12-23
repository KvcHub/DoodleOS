(function(){
  const root = document.getElementById('pg-root');
  if (!root) return;

  const PERMS = {
    files: { label: 'Open & save files', purpose: 'Open and save your documents', asked: false },
    ai: { label: 'On-device AI', purpose: 'Summarize and draft text locally on this computer', asked: true },
    notifications: { label: 'Notifications', purpose: 'Show alerts when a task finishes', asked: true },
    clipboard: { label: 'Clipboard', purpose: 'Read text you copy when you click Paste', asked: true },
    camera: { label: 'Camera', purpose: 'Take photos inside the app', asked: true },
    network: { label: 'Internet access', purpose: 'Sync with api.example.com', asked: false }
  };

  const nameIn = document.getElementById('pg-name');
  const codeEl = document.getElementById('pg-code');
  const copyBtn = document.getElementById('pg-copy');
  const prevTitle = document.getElementById('pg-prev-name');
  const prevId = document.getElementById('pg-prev-id');
  const prevIco = document.getElementById('pg-prev-ico');
  const prevNet = document.getElementById('pg-prev-net');
  const prevList = document.getElementById('pg-prev-list');
  const checks = Array.from(root.querySelectorAll('input[type=checkbox]'));

  function slug(s){
    return (s || 'MyApp').replace(/[^A-Za-z0-9]/g, '') || 'MyApp';
  }

  function update(){
    const appName = (nameIn.value || 'Quick Notes').trim() || 'Quick Notes';
    const appId = 'com.example.' + slug(appName).toLowerCase();
    const chosen = {};
    const listItems = [];
    let hasNet = false;

    checks.forEach(c => {
      if (!c.checked) return;
      const k = c.value;
      if (k === 'network') {
        hasNet = true;
        chosen.network = { hosts: ['api.example.com'], purpose: PERMS.network.purpose };
      } else {
        chosen[k] = PERMS[k].purpose;
      }
      listItems.push(PERMS[k]);
    });

    const manifest = {
      id: appId,
      name: appName,
      version: '1.0.0',
      developer: 'Example Studio',
      icon: 'icon.svg',
      entry: 'index.html',
      permissions: chosen,
      privacy: { collects: [], tracking: false }
    };

    codeEl.textContent = JSON.stringify(manifest, null, 2);
    prevTitle.textContent = appName;
    prevId.textContent = appId + ' · Version 1.0.0';
    prevIco.textContent = appName.charAt(0).toUpperCase();

    if (hasNet) {
      prevNet.className = 'pg-badge net';
      prevNet.textContent = 'Connects only to api.example.com';
    } else {
      prevNet.className = 'pg-badge off';
      prevNet.textContent = '100% offline · Kernel network namespace blocked';
    }

    if (!listItems.length) {
      prevList.innerHTML = '<li><div><b>No special permissions</b><span>Runs completely isolated in its own sandbox.</span></div></li>';
    } else {
      prevList.innerHTML = listItems.map(it =>
        `<li><div><b>${it.label}</b><span>${it.purpose}</span></div>${it.asked ? '<span class="pg-ask">asks first</span>' : ''}</li>`
      ).join('');
    }
  }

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

  nameIn.addEventListener('input', update);
  checks.forEach(c => c.addEventListener('change', update));
  copyBtn.addEventListener('click', async () => {
    if (!(await copyText(codeEl.textContent || ''))) return;
    copyBtn.textContent = 'Copied!';
    copyBtn.classList.add('done');
    setTimeout(() => { copyBtn.textContent = 'Copy'; copyBtn.classList.remove('done'); }, 1800);
  });

  update();
})();
