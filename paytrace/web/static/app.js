// Shared bits for every page: header, footer, theme toggle, formatting, icons, scroll reveal.

const PT = (() => {
  const ICONS = {
    arrow: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M3 8h10M9 4l4 4-4 4"/></svg>',
    check: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 8.5l3 3 7-7"/></svg>',
    clock: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"><circle cx="8" cy="8" r="6"/><path d="M8 4.8V8l2.2 1.4"/></svg>',
    alert: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M8 2.2l6.2 11H1.8z"/><path d="M8 6.5v3M8 11.6v.1"/></svg>',
    x: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"><path d="M4 4l8 8M12 4l-8 8"/></svg>',
    dot: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5"><circle cx="8" cy="8" r="2.5"/></svg>',
    search: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><circle cx="7" cy="7" r="4.5"/><path d="M10.5 10.5L14 14"/></svg>',
    shield: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"><path d="M8 1.8l5 2v4c0 3.2-2.2 5.3-5 6.4-2.8-1.1-5-3.2-5-6.4v-4z"/><path d="M5.8 8l1.6 1.6 2.9-3"/></svg>',
    link: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"><path d="M6.5 9.5l3-3M7 4.5l1.2-1.2a2.8 2.8 0 014 4L11 8.5M9 11.5l-1.2 1.2a2.8 2.8 0 01-4-4L5 7.5"/></svg>',
    book: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"><path d="M3 2.5h7.5a2 2 0 012 2v9H5a2 2 0 01-2-2z"/><path d="M3 11.5a2 2 0 012-2h7.5"/></svg>',
    send: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"><path d="M14 2L7 9M14 2l-4.5 12L7 9 2 6.5z"/></svg>',
    user: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"><circle cx="8" cy="5.5" r="2.7"/><path d="M2.8 14c.6-2.7 2.7-4.3 5.2-4.3s4.6 1.6 5.2 4.3"/></svg>',
    bank: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round"><path d="M2 6.2L8 2.5l6 3.7z"/><path d="M3.5 6.5v5.5M6.5 6.5v5.5M9.5 6.5v5.5M12.5 6.5v5.5M2 13.5h12"/></svg>',
    copy: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5"><rect x="5" y="5" width="8.5" height="8.5" rx="1.5"/><path d="M11 5V3.8A1.3 1.3 0 009.7 2.5H3.8a1.3 1.3 0 00-1.3 1.3v5.9A1.3 1.3 0 003.8 11H5"/></svg>',
  };

  const RAIL = {
    bank: { name: 'GTBank', short: 'B', cls: 'b', label: 'Bank transfer' },
    gateway: { name: 'Paystack', short: 'P', cls: 'g', label: 'Card payment' },
    wallet: { name: 'OPay', short: 'O', cls: 'w', label: 'OPay wallet' },
    books: { name: 'Your books', short: '₦', cls: '', label: 'Books' },
  };

  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const money = (n) => `${n < 0 ? '-' : ''}₦${Math.abs(n).toLocaleString('en-NG', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  const parse = (s) => (s ? new Date(s.replace(' ', 'T')) : null);
  const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const DAY = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
  const pad = (n) => String(n).padStart(2, '0');
  const date = (s) => { const d = parse(s); return d ? `${d.getDate()} ${MON[d.getMonth()]}` : '—'; };
  const time = (s) => { const d = parse(s); return d ? `${pad(d.getHours())}:${pad(d.getMinutes())}` : ''; };
  const dateTime = (s) => (s ? `${date(s)}, ${time(s)}` : '—');
  const longNow = (s) => { const d = parse(s); return `${DAY[d.getDay()]} ${d.getDate()} ${MON[d.getMonth()]} ${d.getFullYear()}, ${time(s)}`; };
  const ago = (from, to) => {
    const ms = parse(to) - parse(from); const h = ms / 36e5;
    if (h < 1) return `${Math.max(1, Math.round(ms / 6e4))} min`;
    if (h < 48) return `${Math.round(h)} h`;
    return `${Math.round(h / 24)} days`;
  };
  const words = (s) => String(s || '').replace(/_/g, ' ');
  const cap = (s) => { s = words(s); return s.charAt(0).toUpperCase() + s.slice(1); };
  // The agent speaks in good / warn / bad / info; the design system calls them ok / warn / danger / info.
  const tone = (t) => ({ good: 'ok', bad: 'danger', warn: 'warn', info: 'info' }[t] || 'info');
  const railDot = (rail) => `<span class="rail-dot ${RAIL[rail].cls}" aria-hidden="true">${RAIL[rail].short}</span>`;

  const NAV = [
    ['/', 'Home'],
    ['/investigate', 'Investigate'],
    ['/protect', 'Protect'],
    ['/cases', 'Demo cases'],
    ['/history', 'Case history'],
  ];

  function header(nowText) {
    const here = location.pathname.replace(/\/$/, '') || '/';
    const links = NAV.map(([href, label]) => `<a href="${href}"${href === here ? ' aria-current="page"' : ''}>${label}</a>`).join('');
    return `
      <a class="skip" href="#main">Skip to content</a>
      <header class="site-header">
        <div class="wrap">
          <a class="brand" href="/" aria-label="PayTrace home"><span class="coin">P</span><span class="brand-name">PayTrace</span></a>
          <nav class="nav" id="pt-nav" aria-label="Main">${links}</nav>
          <div class="header-end">
            <span class="clock mono" id="pt-clock">${nowText ? 'Now · ' + esc(nowText) : ''}</span>
            <span class="pill-warn" title="All payments are simulated">Simulated</span>
            <button class="icon-btn" id="pt-theme" type="button" aria-label="Change theme">
              <svg class="moon" width="17" height="17" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"><path d="M13.5 9.6A5.8 5.8 0 016.4 2.5a5.8 5.8 0 107.1 7.1z"/></svg>
              <svg class="sun" width="17" height="17" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"><circle cx="8" cy="8" r="3"/><path d="M8 1.5v1.3M8 13.2v1.3M1.5 8h1.3M13.2 8h1.3M3.4 3.4l.9.9M11.7 11.7l.9.9M3.4 12.6l.9-.9M11.7 4.3l.9-.9"/></svg>
            </button>
            <button class="icon-btn menu-btn" id="pt-menu" type="button" aria-label="Menu" aria-expanded="false" aria-controls="pt-nav">
              <svg width="18" height="18" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><path d="M2.5 4.5h11M2.5 8h11M2.5 11.5h11"/></svg>
            </button>
          </div>
        </div>
      </header>`;
  }

  function footer() {
    return `<footer class="site"><div class="wrap">
      <span>PayTrace is a portfolio demo on a simulated Nigerian shop. GTBank, Paystack, OPay and the other banks named here are real companies with no connection to it: every transaction, failure, outage and receipt is invented and says nothing about how they actually perform.</span>
      <span class="mono">Simulated data · ₦ NGN</span>
      <span class="credit">Built by <a href="https://github.com/Mocdew">Erinfolami Olumide</a> · <a href="https://github.com/Mocdew/PayTrace">Source code on GitHub</a></span>
    </div></footer>`;
  }

  function setTheme(t) {
    document.documentElement.setAttribute('data-theme', t);
    try { localStorage.setItem('pt-theme', t); } catch (e) { /* storage blocked: theme just won't persist */ }
  }

  // Motion is skipped for visitors whose device asks for less of it, the same test the stylesheet uses.
  const motionOK = () => !!window.matchMedia && window.matchMedia('(prefers-reduced-motion: no-preference)').matches;

  // A number marked data-count (data-format="money" for naira) counts up from zero. Its width is held while it
  // counts so nothing around it shifts, and the page's own text is put back at the end.
  function countUp(el, delay = 0) {
    const to = Number(el.dataset.count);
    if (!motionOK() || !Number.isFinite(to) || !to) return;
    const final = el.textContent;
    const fmt = el.dataset.format === 'money' ? (n) => money(Math.round(n)) : (n) => String(Math.round(n));
    el.style.minWidth = `${el.getBoundingClientRect().width}px`;
    el.textContent = fmt(0);
    let start;
    const step = (t) => {
      if (start === undefined) start = t + delay;
      const k = Math.min(Math.max((t - start) / 900, 0), 1);
      if (k < 1) { el.textContent = fmt(to * (1 - (1 - k) ** 3)); requestAnimationFrame(step); } else { el.textContent = final; el.style.minWidth = ''; }
    };
    requestAnimationFrame(step);
  }

  // Things fade up as they scroll into view. Pages call reveal(root, selector) after drawing new content. Whatever
  // comes into view together is staggered, and data-count numbers inside count up as they appear.
  let watcher;
  function reveal(root = document, selector = '.reveal') {
    const els = [...root.querySelectorAll(selector)];
    if (!('IntersectionObserver' in window)) { els.forEach((e) => e.classList.add('reveal', 'in')); return; }
    watcher = watcher || new IntersectionObserver((entries) => {
      let n = 0;
      entries.forEach((en) => {
        if (!en.isIntersecting) return;
        const el = en.target;
        watcher.unobserve(el);
        const delay = Math.min(n++, 6) * 70;
        if (delay) el.style.animationDelay = `${delay}ms`;
        // A journey timeline inside steps in one stop at a time, just after its card.
        el.querySelectorAll('.tl li').forEach((li, i) => { li.style.animationDelay = `${delay + 200 + Math.min(i, 10) * 90}ms`; });
        el.classList.add('in');
        el.querySelectorAll('[data-count]').forEach((c) => countUp(c, delay));
      });
    }, { rootMargin: '0px 0px -8% 0px' });
    els.forEach((e) => { e.classList.add('reveal'); watcher.observe(e); });
  }

  async function api(path, body) {
    const r = await fetch(path, body === undefined ? undefined
      : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    const data = await r.json().catch(() => ({}));
    if (!r.ok) {
      const d = data.detail;
      throw new Error(Array.isArray(d) ? d.map((x) => x.msg).join('; ') : d || `Request failed (${r.status})`);
    }
    return data;
  }

  function mount() {
    document.body.insertAdjacentHTML('afterbegin', header());
    document.body.insertAdjacentHTML('beforeend', footer());
    const btn = document.getElementById('pt-theme');
    let settle;
    btn.addEventListener('click', () => {
      const html = document.documentElement;
      if (motionOK()) {
        // Colours cross-fade and the sun/moon turns; the classes come off again once that's done.
        html.classList.add('theme-fade');
        btn.classList.add('turn');
        clearTimeout(settle);
        settle = setTimeout(() => { html.classList.remove('theme-fade'); btn.classList.remove('turn'); }, 450);
      }
      setTheme(html.getAttribute('data-theme') === 'dark' ? 'light' : 'dark');
    });
    // Phone menu: the button opens and closes the links; Escape or a tap elsewhere closes them.
    const head = document.querySelector('.site-header'), menu = document.getElementById('pt-menu');
    const openMenu = (on) => { head.classList.toggle('open', on); menu.setAttribute('aria-expanded', String(on)); };
    menu.addEventListener('click', (e) => { e.stopPropagation(); openMenu(!head.classList.contains('open')); });
    document.addEventListener('click', (e) => { if (!head.contains(e.target)) openMenu(false); });
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && head.classList.contains('open')) { openMenu(false); menu.focus(); } });
    reveal();
    api('/api/meta').then((m) => {
      const c = document.getElementById('pt-clock');
      if (c) c.textContent = `${m.business_name} · ${longNow(m.now)}`;
    }).catch(() => {});
  }

  return { ICONS, RAIL, tone, esc, money, date, time, dateTime, longNow, ago, words, cap, railDot, api, mount, reveal };
})();

document.addEventListener('DOMContentLoaded', PT.mount);
