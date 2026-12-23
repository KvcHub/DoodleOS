(function(){
  const stage = document.getElementById('hwq-stage');
  const stepEl = document.getElementById('hwq-step');
  const fillEl = document.getElementById('hwq-fill');
  if (!stage || !stepEl || !fillEl) return;
  const rel = stage.dataset.release || '1.03';
  let ans = {};
  let hist = [];

  const I = {
    laptop: '<svg class="hd" viewBox="0 0 24 24" aria-hidden="true"><path class="hf" transform="translate(2.3 2.3)" d="M4 4.6q7.81-.58 16 0 .46 5.32 0 10.9-7.41 .56-16 0-.6-5.36 0-10.9z"/><path d="M4 4.6q7.81-.58 16 0 .46 5.32 0 10.9-7.41 .56-16 0-.6-5.36 0-10.9zM1.9 19.7q10.32-.93 20.2 0M9.5 8.7v.1M14.5 8.7v.1M10 11.3q2.02 1.6 4 0"/></svg>',
    terminal: '<svg class="hd" viewBox="0 0 24 24" aria-hidden="true"><path class="hf" transform="translate(2.6 1.7)" d="M3.1 4.8q8.4-.45 17.8 0 .49 7.25 0 14.4-9.31 .31-17.8 0-.06-7 0-14.4z"/><path d="M3.1 4.8q8.4-.45 17.8 0 .49 7.25 0 14.4-9.31 .31-17.8 0-.06-7 0-14.4zM6.9 9q1.33 .85 3 2.9-1.01 1.25-3.1 2.8M12.3 15.1q2.31-.14 4.2-.1"/></svg>',
    mac: '<svg class="hd" viewBox="0 0 24 24" aria-hidden="true"><path class="hf" transform="translate(2.6 1.7)" d="M3 4.2q9.44-.24 18 0-.01 5.69 0 12-8.65 .08-18 0-.86-5.48 0-12z"/><path d="M3 4.2q9.44-.24 18 0-.01 5.69 0 12-8.65 .08-18 0-.86-5.48 0-12zM12 16.6q-.09 2.13 0 3.7M7.7 20.5q4.15-.55 8.6 0"/></svg>',
    wrench: '<svg class="hd" viewBox="0 0 24 24" aria-hidden="true"><path class="hf" transform="translate(2.3 2.3)" d="M18.4 3.7c-3.95-2.32-8.18 1.69-7.2 6.3q-4.31 3.74-7.6 7.5c-1.56 2.27 1.22 4.83 3 2.9q4.05-4.03 7.4-7.5c4.92 1.16 7.92-2.7 6.4-7.2q-1.36 1.4-3.3 3.4-1.91-.24-2.9-.4-.13-1.07-.3-2.9 1.67-1.56 4.5-2.1z"/><path d="M18.4 3.7c-3.95-2.32-8.18 1.69-7.2 6.3q-4.31 3.74-7.6 7.5c-1.56 2.27 1.22 4.83 3 2.9q4.05-4.03 7.4-7.5c4.92 1.16 7.92-2.7 6.4-7.2q-1.36 1.4-3.3 3.4-1.91-.24-2.9-.4-.13-1.07-.3-2.9 1.67-1.56 4.5-2.1z"/></svg>',
    phone: '<svg class="hd" viewBox="0 0 24 24" aria-hidden="true"><path class="hf" transform="translate(2.6 1.7)" d="M6 2.6q5.47-.95 12 0-.07 9.36 0 18.8-6.62 .63-12 0-.69-9.38 0-18.8z"/><path d="M6 2.6q5.47-.95 12 0-.07 9.36 0 18.8-6.62 .63-12 0-.69-9.38 0-18.8zM12 18v.1M10.2 5.2q2.09 .39 3.6 0"/></svg>',
    spark: '<svg class="hd" viewBox="0 0 24 24" aria-hidden="true"><path class="hf" transform="translate(2.5 2)" d="M11.8 2.7q.69 5.3 2.9 7.2 1.91 1.15 6.5 2.1-4.7 1.34-6.7 2.5-1.15 1.51-2.6 6.9-.9-5.89-2.7-7Q7 13.3 2.8 12.1q4.38-1.16 6.5-2.4 2.12-1.23 2.5-7z"/><path d="M11.8 2.7q.69 5.3 2.9 7.2 1.91 1.15 6.5 2.1-4.7 1.34-6.7 2.5-1.15 1.51-2.6 6.9-.9-5.89-2.7-7Q7 13.3 2.8 12.1q4.38-1.16 6.5-2.4 2.12-1.23 2.5-7z"/></svg>',
    clock: '<svg class="hd" viewBox="0 0 24 24" aria-hidden="true"><path class="hf" transform="translate(2.3 2.3)" d="M12.200 2.900c5.300-.1 9 3.800 8.900 9 0 5.300-3.700 9.200-9 9.200-5.300-.1-9.200-3.800-9.200-9 0-5.200 3.800-9.100 8.900-9.300"/><path d="M12.2 2.9c5.15-.33 8.81 3.28 8.9 9 .08 4.69-4.2 8.91-9 9.2-5.13-.16-9.65-3.44-9.2-9 .39-5.1 4.05-9.17 8.9-9.3M12 6.8q.03 2.61 .1 5.3 1.23 1.25 3.1 2.9"/></svg>',
    help: '<svg class="hd" viewBox="0 0 24 24" aria-hidden="true"><path class="hf" transform="translate(2.5 2)" d="M12.200 2.900c5.300-.1 9 3.800 8.900 9 0 5.300-3.700 9.200-9 9.200-5.300-.1-9.200-3.800-9.200-9 0-5.200 3.800-9.100 8.900-9.300"/><path d="M12.2 2.9c4.71 .06 9.04 3.39 8.9 9 .29 5.41-3.66 9.5-9 9.2-5.25-.45-9.69-3.69-9.2-9 .58-5.45 4.21-9.62 8.9-9.3M9.1 9.1c.95-3.5 6.01-2.61 5.9 .3 .15 2.11-2.41 2.2-3 4.5M12 17.1v.1"/></svg>',
    cpu: '<svg class="hd" viewBox="0 0 24 24" aria-hidden="true"><path class="hf" transform="translate(2.3 2.3)" d="M6.1 6q5.58-.88 11.8 0 .01 5.57 0 11.9-6.12 .62-11.8 0-.09-6.42 0-11.9z"/><path d="M6.1 6q5.58-.88 11.8 0 .01 5.57 0 11.9-6.12 .62-11.8 0-.09-6.42 0-11.9zM9.1 2.3q-.06 1.95 0 3.4M15 2.2q-.3 1.57 0 3.5M9 18.3q.01 1.46 .1 3.5M15 18.2q-.01 1.39 0 3.6M2.3 9.1q1.54 .21 3.5 0M2.2 15q1.75 .03 3.5 0M18.3 9q1.4 .01 3.5 .1M18.2 15.1q1.38 .07 3.6-.1M10 10.7v.1M14.1 10.7v.1M10 13.6q2 1.7 4 0"/></svg>',
    check: '<svg class="hd" viewBox="0 0 24 24" aria-hidden="true"><path d="M4.2 12.7q2.64 2.44 5.2 5.3Q14.4 11.27 20.1 6"/></svg>',
    lock: '<svg class="hd" viewBox="0 0 24 24" aria-hidden="true"><path class="hf" transform="translate(2.5 2)" d="M4.9 10.9q7.54-.45 14.2 0 1.33 5.33-.1 9.9-7.25 1.39-13.9 0-.98-4.94-.2-9.9z"/><path d="M4.9 10.9q7.54-.45 14.2 0 1.33 5.33-.1 9.9-7.25 1.39-13.9 0-.98-4.94-.2-9.9zM7.7 10.6C7.05 6.14 8.67 2.83 12.1 2.9c3.58 .1 4.49 2.65 4.2 7.6M9.4 14.5v.1M14.6 14.5v.1M9.8 17.2q1.9 1.4 4.4 0"/></svg>'
  };

  function animateStage(html){
    stage.classList.remove('hwq-stage');
    void stage.offsetWidth;
    stage.innerHTML = html;
    stage.classList.add('hwq-stage');
  }

  function renderStart(){
    stepEl.textContent = '20-second check';
    fillEl.className = 'p0';
    animateStage(`
      <div class="hwq-start">
        <div>
          <h2 id="hwq-q">Check if DoodleOS fits your device</h2>
          <p>Answer 2 to 4 plain-English questions—no specs sheet needed. We’ll tell you which download to pick, whether you need a USB stick, and if Local AI will run smoothly.</p>
          <button type="button" class="btn sun" id="hwq-go">Start the check →</button>
        </div>
        <div class="hwq-pills" aria-hidden="true">
          <span class="hwq-pill">${I.laptop}Windows &amp; Linux PCs</span>
          <span class="hwq-pill">${I.mac}Intel &amp; Apple Silicon Macs</span>
          <span class="hwq-pill">${I.wrench}MrChromebox Chromebooks</span>
          <span class="hwq-pill">${I.spark}Local AI readiness</span>
        </div>
      </div>`);
    document.getElementById('hwq-go').addEventListener('click', () => { hist = [renderStart]; q1(); });
  }

  function renderQ(stepLabel, pctCls, title, sub, opts){
    stepEl.textContent = stepLabel;
    fillEl.className = pctCls;
    let html = `<h2 id="hwq-q">${title}</h2><p class="hwq-sub">${sub}</p><div class="hwq-opts">`;
    for (const o of opts){
      html += `<button type="button" class="hwq-opt" data-val="${o.v}"><span class="hwq-ico" aria-hidden="true">${o.i}</span><div><b>${o.t}</b><span>${o.s}</span></div></button>`;
    }
    html += `</div>`;
    if (hist.length){
      html += `<div class="hwq-nav"><button type="button" class="hwq-back" id="hwq-back">← Back</button></div>`;
    }
    animateStage(html);
    stage.querySelectorAll('.hwq-opt').forEach(btn => btn.addEventListener('click', () => {
      const o = opts.find(x => x.v === btn.dataset.val);
      if (o) o.next();
    }));
    const back = document.getElementById('hwq-back');
    if (back) back.addEventListener('click', () => { const fn = hist.pop(); if (fn) fn(); });
  }

  function renderRes(kind, badgeClass, badgeText, title, body, bullets, ctaHref, ctaText){
    stepEl.textContent = 'Your result';
    fillEl.className = 'p100';
    const lis = bullets.map(b => `<li>${b}</li>`).join('');
    animateStage(`
      <div class="hwq-res ${kind}">
        <span class="hw-b ${badgeClass}">${badgeText}</span>
        <h3>${title}</h3>
        <p>${body}</p>
        ${lis ? `<ul>${lis}</ul>` : ''}
        <div class="hwq-actions">
          ${ctaHref ? `<a class="btn sun small" href="${ctaHref}" ${ctaHref.startsWith('http') ? 'target="_blank" rel="noopener"' : ''}>${ctaText}</a>` : ''}
          <button type="button" class="btn ghost small" id="hwq-restart">Check another device</button>
        </div>
      </div>`);
    document.getElementById('hwq-restart').addEventListener('click', () => { ans = {}; hist = []; renderStart(); });
  }

  function q1(){
    renderQ('Step 1', 'p25', 'What kind of device do you have?', 'Pick the one you want to try DoodleOS on.', [
      {v:'win', i:I.laptop, t:'Windows PC or laptop', s:'Dell, HP, Lenovo, ThinkPad, Asus, custom desktop, etc.', next:()=>{ hist.push(q1); ans.dev='win'; qAge(); }},
      {v:'linux', i:I.terminal, t:'Linux PC or laptop', s:'Already running Ubuntu, Fedora, Mint, Debian, etc.', next:()=>{ hist.push(q1); ans.dev='linux'; qAge(); }},
      {v:'mac', i:I.mac, t:'Mac', s:'MacBook Air/Pro, iMac, Mac mini, or Mac Studio.', next:()=>{ hist.push(q1); ans.dev='mac'; qMac(); }},
      {v:'cb', i:I.wrench, t:'Chromebook', s:'ChromeOS laptop (okay if unlocked with MrChromebox).', next:()=>{ hist.push(q1); ans.dev='cb'; qCb(); }},
      {v:'mobile', i:I.phone, t:'Phone, iPad, or Android tablet', s:'Handheld touchscreen devices.', next:()=>{ hist.push(q1); renderRes('no','hw-n','Doesn’t work','Not for phones or tablets','DoodleOS is built for PCs and laptops. Phones, iPads, and Android tablets lock down their startup in a different way.',['Try DoodleOS on a spare laptop, desktop, or inside a virtual machine on a Mac or PC.'], '/#download', 'See downloads anyway'); }}
    ]);
  }

  function qAge(){
    renderQ('Step 2', 'p50', 'Roughly how old is your PC?', 'Almost any 64-bit computer from the last 10–12 years has UEFI startup.', [
      {v:'modern', i:I.spark, t:'Made in the last ~10 years (2014+)', s:'Most modern laptops and desktops.', next:()=>{ hist.push(qAge); ans.age='modern'; qRam(); }},
      {v:'unsure', i:I.help, t:'Not sure (Windows 8, 10, or 11)', s:'Probably built between 2012 and 2016.', next:()=>{ hist.push(qAge); ans.age='unsure'; qRam(); }},
      {v:'old', i:I.clock, t:'Older than 2012 (Windows 7 / XP)', s:'Very old 32-bit or legacy BIOS-only machines.', next:()=>{ hist.push(qAge); renderRes('no','hw-n','Likely won’t boot','Probably too old for UEFI','DoodleOS requires a 64-bit processor and UEFI startup, which leaves out most PCs built before 2012.',['If your PC actually has a 64-bit CPU and UEFI in its BIOS settings, you can still test it safely from a USB stick without changing anything.'], '/docs/install', 'Read the install guide'); }}
    ]);
  }

  function qRam(){
    renderQ('Step 3', 'p75', 'How much memory (RAM) does it have?', 'Most laptops from the last 6 years have at least 8 GB.', [
      {v:'8plus', i:I.spark, t:'8 GB or more', s:'Great for everything, including optional Local AI.', next:()=>{ hist.push(qRam); ans.ram='8plus'; qGpu(); }},
      {v:'4to6', i:I.check, t:'4 GB to 6 GB', s:'Enough for the desktop and everyday apps.', next:()=>{ hist.push(qRam); ans.ram='4to6'; qGpu(); }},
      {v:'low', i:I.lock, t:'Less than 4 GB', s:'Very tight for a modern desktop.', next:()=>{ hist.push(qRam); renderRes('no','hw-n','Not enough memory','DoodleOS needs at least 4 GB of RAM','With less than 4 GB of memory, modern apps and the installer won’t have enough room to run smoothly.',['Look for a lightweight Linux distribution if your computer has 2 GB of RAM.'], null, ''); }}
    ]);
  }

  function qGpu(){
    renderQ('Step 4', 'p90', 'What graphics chip does it use?', 'If you don’t know, it’s almost certainly Intel or AMD built-in graphics.', [
      {v:'intel_amd', i:I.cpu, t:'Intel, AMD Radeon, or “Not sure”', s:'Standard built-in or Radeon graphics.', next:()=>{
        hist.push(qGpu);
        const notes = [
          `Download the <b>Intel &amp; AMD (amd64)</b> version of DoodleOS ${rel}.`,
          ans.dev === 'win' ? (ans.ram === '8plus' ? 'You can install right from Windows without a USB stick using <code>from-windows.ps1</code>.' : 'With 4 GB RAM, use a USB stick to install (the no-USB installer needs 6 GB).') : 'You can install right from Linux without a USB stick using <code>from-linux.sh</code>.',
          ans.ram === '8plus' ? 'You have enough memory to turn on optional <b>Local AI</b> in Settings › AI.' : 'Everyday apps will run fine; leave optional Local AI off (it wants 8 GB+ RAM).',
          'Secure Boot can stay turned on.'
        ];
        renderRes('good','hw-s','Should work great!','Your PC looks ready for DoodleOS','Everything you picked matches DoodleOS’s built-in drivers. You can try it risk-free before installing.', notes, '/#download', `Download DoodleOS ${rel}`);
      }},
      {v:'nvidia', i:I.mac, t:'NVIDIA GeForce / RTX', s:'Dedicated NVIDIA gaming or workstation card.', next:()=>{
        hist.push(qGpu);
        const notes = [
          `Download the <b>Intel &amp; AMD (amd64)</b> version of DoodleOS ${rel}.`,
          'DoodleOS uses the open <code>nouveau</code> driver—the desktop works, but heavy 3D games and Local AI will be slower than with NVIDIA’s proprietary driver.',
          'Test it from a USB stick first to make sure your exact card shows a crisp picture before installing.'
        ];
        renderRes('ok','hw-l','Works, with limits','Desktop should work, but NVIDIA has limits','NVIDIA’s proprietary driver isn’t bundled in DoodleOS yet, so everyday work is fine while gaming and GPU AI are slower.', notes, '/#download', 'Download & test on USB');
      }}
    ]);
  }

  function qMac(){
    renderQ('Step 2', 'p65', 'Which kind of Mac is it?', 'Click the Apple menu → About This Mac if you aren’t sure.', [
      {v:'apple', i:I.cpu, t:'Apple Silicon (M1, M2, M3, M4)', s:'Macs made from late 2020 onward.', next:()=>{
        hist.push(qMac);
        renderRes('ok','hw-t','Works in a VM','Run DoodleOS inside UTM or Parallels','Bare-metal Apple Silicon isn’t ready yet, but DoodleOS ARM64 is actively tested in virtual machines on Apple Silicon Macs.',[
          `Download the <b>ARM64</b> ISO of DoodleOS ${rel}.`,
          'Install the free <b>UTM</b> app (built on QEMU), create a Linux VM, and boot the ISO.',
          'Everything—including disk encryption and update rollbacks—is tested on ARM64 VMs.'
        ], '/#download', 'Get the ARM64 ISO');
      }},
      {v:'intel', i:I.mac, t:'Older Intel Mac', s:'Macs made before late 2020.', next:()=>{
        hist.push(qMac);
        renderRes('ok','hw-l','Limited','Boots from USB, but watch out for Wi-Fi','Intel Macs can boot DoodleOS (amd64) from a USB stick, though Apple’s Broadcom Wi-Fi chips and T2 security chips (2018–2020) often need extra drivers.',[
          'Keep an Ethernet cable or a cheap USB Wi-Fi dongle handy during setup.',
          'Test keyboard, trackpad, sound, and Wi-Fi from a USB stick before touching macOS.'
        ], '/docs/install', 'Read the install guide');
      }}
    ]);
  }

  function qCb(){
    renderQ('Step 2', 'p65', 'Have you unlocked your Chromebook with MrChromebox?', 'Stock Chromebooks lock out other operating systems—but MrChromebox UEFI firmware unlocks supported Intel/AMD models.', [
      {v:'mrchromebox', i:I.check, t:'Yes — flashed MrChromebox UEFI', s:'Intel/AMD Chromebook with Full ROM or RW_LEGACY UEFI.', next:()=>{
        hist.push(qCb);
        renderRes('ok','hw-l','Okay (MrChromebox)','Should work like a regular PC!','Once an Intel or AMD Chromebook is unlocked with MrChromebox UEFI firmware, DoodleOS boots from a USB stick just like a normal laptop.',[
          `Download the <b>Intel &amp; AMD (amd64)</b> ISO of DoodleOS ${rel} and write it to a USB stick.`,
          'Double-check built-in audio and keyboard mapping in the live session before clicking Install (some Chromebook audio chips need extra quirks).',
          'Make sure you have at least <b>4 GB RAM</b> and <b>32 GB storage</b>.'
        ], '/#download', `Download DoodleOS ${rel}`);
      }},
      {v:'willing', i:I.wrench, t:'Not yet, but I’m willing to flash MrChromebox', s:'Intel or AMD Chromebook and happy to tinker.', next:()=>{
        hist.push(qCb);
        renderRes('ok','hw-l','Okay if hacked with MrChromebox','You’ll need MrChromebox UEFI firmware first','Stock ChromeOS won’t boot DoodleOS directly, so you first need to disable write-protect and flash UEFI firmware using the MrChromebox script.',[
          'Check if your exact Chromebook board is supported at <a href="https://docs.mrchromebox.tech/" target="_blank" rel="noopener">docs.mrchromebox.tech</a>.',
          'Once MrChromebox UEFI is installed, boot the <b>amd64</b> DoodleOS ISO from a USB stick and test Wi-Fi, sound, and trackpad first.'
        ], 'https://docs.mrchromebox.tech/', 'Open MrChromebox docs');
      }},
      {v:'stock', i:I.lock, t:'No — keeping it stock (or ARM Chromebook)', s:'MediaTek / Snapdragon Chromebook, or school/work-managed device.', next:()=>{
        hist.push(qCb);
        renderRes('no','hw-n','Doesn’t work','Stock &amp; ARM Chromebooks can’t boot DoodleOS','Locked stock Chromebooks, managed school/work devices, and ARM Chromebooks don’t expose standard UEFI startup.',[
          'Only unlocked Intel/AMD Chromebooks running <b>MrChromebox UEFI</b> are okay for DoodleOS.',
          'You can still try DoodleOS on a regular PC or inside a virtual machine.'
        ], null, '');
      }}
    ]);
  }

  renderStart();
})();
