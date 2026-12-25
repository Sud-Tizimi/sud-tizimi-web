(() => {
  const $ = (q, el = document) => el.querySelector(q), $$ = (q, el = document) => [...el.querySelectorAll(q)];
  const stage = $('#stage'), slides = $$('.s'), hub = slides.findIndex((s) => s.id === 'hub'), lastTalk = hub - 1;
  const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
  let scene = null;
  try { scene = createScene($('#sky'), calm); } catch (e) { console.error(e); }
  let at = -1, step = 0, started = 0, notes = null;

  /* --- Content that is built once ---------------------------------------- */
  const questions = slides.filter((s) => s.dataset.q);
  $('.hub').innerHTML = questions.map((s, i) => `<li><button type="button" data-go="${hub + 1 + i}"><span>${i + 1}</span>${s.dataset.q}</button></li>`).join('');
  for (const line of DECK.contacts) { const p = document.createElement('p'); p.textContent = line; $('#contacts').append(p); }

  /* --- Moving through the talk -------------------------------------------- */
  const steps = (i) => +(slides[i].dataset.steps || 0);
  function count(el, to) {
    if (calm) { el.textContent = to; return; }
    const from = performance.now() + 250, time = 1500;
    const run = (now) => {
      const p = Math.min(1, Math.max(0, (now - from) / time));
      el.textContent = Math.round(to * (1 - Math.pow(1 - p, 4)));
      if (p < 1 && el.isConnected) requestAnimationFrame(run);
    };
    requestAnimationFrame(run);
  }
  function go(i, s = 0) {
    i = Math.max(0, Math.min(slides.length - 1, i)); s = Math.max(0, Math.min(steps(i), s));
    if (i === at && s === step) return;
    const moved = i !== at, el = slides[i];
    at = i; step = s;
    slides.forEach((x, k) => { x.classList.toggle('on', k === i); x.classList.toggle('step1', k === i && s > 0); x.inert = k !== i; });
    const day = el.classList.contains('qa');
    document.body.classList.toggle('day', day); document.body.classList.remove('blank'); $('#blank').classList.remove('on');
    stage.style.setProperty('--p', Math.min(1, (i + (steps(i) ? s / 2 : 0)) / lastTalk));
    if (scene) scene.go((s && el.dataset.scene1) || el.dataset.scene || 'gone', +(el.dataset.dawn || 1), day);
    if (moved && !s) $$('[data-count]', el).forEach((n) => count(n, +n.dataset.count));
    if (s === 1) $$('[data-count1]', el).forEach((n) => count(n, +n.dataset.count1));
    if (i > 0 && i <= lastTalk && !started) started = Date.now();
    if (i === 0) started = 0;
    history.replaceState(null, '', '#' + (i + 1) + (s ? '.' + s : ''));
    tell();
  }
  const next = () => (step < steps(at) ? go(at, step + 1) : at === slides.length - 1 ? go(hub) : go(at + 1));
  const prev = () => (step > 0 ? go(at, step - 1) : at > 0 && go(at - 1, steps(at - 1)));

  /* --- The speaker's window ------------------------------------------------ */
  function openNotes() {
    notes = window.open('', 'faysal-notes', 'width=900,height=760');
    if (!notes) return;
    notes.document.open();
    notes.document.write(`<!doctype html><html lang="uz"><meta charset="utf-8"><title>Maʼruzachi: Faysal AI</title><style>
      :root{--ink:#101b3a;--soft:#50607f;--gold:#f3d58c;--bad:#a3261b;--rule:#d5dfe6;--bg:#f6fafb;--face:system-ui,sans-serif}
      body{margin:0;padding:28px 36px;font:400 27px/1.5 var(--face);color:var(--ink);background:var(--bg)}
      header{display:flex;align-items:baseline;gap:28px;border-bottom:2px solid var(--rule);padding-bottom:16px}
      #clock{font-size:64px;font-weight:650;font-variant-numeric:tabular-nums;line-height:1} #clock.late{color:var(--bad)}
      #plan,#where,footer{font-size:19px;color:var(--soft)} #where{margin-left:auto}
      p{margin:20px 0 0} mark{background:var(--gold);padding:0 6px;border-radius:5px} footer{margin-top:32px;border-top:2px solid var(--rule);padding-top:14px}</style>
      <header><span id="clock">0:00</span><span id="plan"></span><span id="where"></span></header><main id="text"></main><footer id="next"></footer></html>`);
    notes.document.close();
    notes.addEventListener('keydown', key);
    tell();
  }
  const mmss = (s) => Math.floor(s / 60) + ':' + String(Math.floor(s % 60)).padStart(2, '0');
  const due = (i) => slides.slice(0, i + 1).reduce((n, s) => n + +(s.dataset.sec || 0), 0);
  function tell() {
    if (!notes || notes.closed) return;
    const d = notes.document, el = slides[at], after = slides[at + 1];
    $('#text', d).innerHTML = $('aside', el)?.innerHTML || '';
    $('#where', d).textContent = at <= lastTalk ? `${at + 1} / ${lastTalk + 1}` : 'Savollar';
    $('#plan', d).textContent = at <= lastTalk ? `shu slayd ${mmss(due(at))} gacha, jami ${mmss(due(lastTalk))}` : '';
    $('#next', d).textContent = at < lastTalk ? 'Keyingisi: ' + $('h1, h2', after).textContent : '1–8: javob, Esc: roʻyxat';
    tick();
  }
  function tick() {
    if (!notes || notes.closed) return;
    const c = $('#clock', notes.document), s = started ? (Date.now() - started) / 1000 + +slides[0].dataset.sec : 0;
    c.textContent = mmss(s); c.className = at <= lastTalk && s > due(at) + 4 ? 'late' : '';
  }
  setInterval(tick, 500);

  /* --- Keys, clicker, mouse ------------------------------------------------- */
  function key(e) {
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    const k = e.key, onButton = e.target.closest && e.target.closest('button');
    if ($('#help').open) { if (k !== 'Escape') $('#help').close(); return; }
    if ((k === ' ' || k === 'Enter') && onButton) return;
    const act = { ArrowRight: next, ArrowDown: next, PageDown: next, ' ': next, Enter: next, ArrowLeft: prev, ArrowUp: prev, PageUp: prev, Backspace: prev, Home: () => go(0), Escape: () => at > hub && go(hub) }[k];
    if (act) { e.preventDefault(); return act(); }
    if (/^[1-8]$/.test(k) && at >= hub) return go(hub + +k);
    const c = e.code;
    if (c === 'KeyF') document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen?.();
    else if (c === 'KeyS') openNotes();
    else if (c === 'KeyQ') go(hub);
    else if (c === 'KeyB' || k === '.') $('#blank').classList.toggle('on');
    else if (k === '?' || c === 'KeyH') $('#help').showModal();
  }
  addEventListener('keydown', key);
  addEventListener('click', (e) => {
    if (e.target.closest('dialog')) return;
    const b = e.target.closest('[data-go]');
    if (b) { b.blur(); return go(+b.dataset.go); }
    if (at < hub) next();
  });
  let still; addEventListener('mousemove', () => { document.body.classList.remove('idle'); clearTimeout(still); still = setTimeout(() => document.body.classList.add('idle'), 2000); });

  function fit() {
    const k = Math.min(innerWidth / 1920, innerHeight / 1080);
    stage.style.setProperty('--k', k); scene?.resize(innerWidth, innerHeight, k);
  }
  addEventListener('resize', fit); fit();
  const [i, s] = location.hash.slice(1).split('.');
  const open = Math.min(slides.length, Math.max(1, +i || 1)) - 1;
  scene?.start(slides[open].dataset.scene || 'gone');
  // The page paints once before the first slide enters, so its entrance is seen.
  document.fonts.ready.then(() => requestAnimationFrame(() => requestAnimationFrame(() => go(open, +s || 0))));
})();
