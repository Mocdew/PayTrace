/* PayTrace front end - plain JavaScript, no build step. */
const $main = document.getElementById("main");
const state = { meta: null, lastLetter: null };

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const money = (x) => (x < 0 ? "-" : "") + "$" + Math.abs(x).toLocaleString("en-US",
  { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const DAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const parse = (iso) => (iso ? new Date(iso.length <= 10 ? iso + "T00:00:00" : iso) : null);
const pad = (n) => String(n).padStart(2, "0");
function when(iso, withDay = true) {
  const d = parse(iso);
  if (!d) return "";
  const date = `${withDay ? DAYS[d.getDay()] + " " : ""}${pad(d.getDate())} ${MONTHS[d.getMonth()]}`;
  return `${date}, ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}
const PROVIDER = { books: "Books", bank: "Harbor Bank", gateway: "Gatewise", wallet: "MoWallet" };
const BOOKS = {
  completed: ["Paid", "good"], awaiting_funds: ["Awaiting funds", "info"], sent: ["Sent", "info"],
  failed: ["Failed", "bad"],
};
const ICON = {
  good: "✓", warn: "!", bad: "!", info: "i",
};
const NODE_ICON = {
  you: '<svg viewBox="0 0 24 24"><path d="M3 10l9-6 9 6"/><path d="M5 10v9h14v-9"/><path d="M10 19v-5h4v5"/></svg>',
  move: '<svg viewBox="0 0 24 24"><path d="M4 12h14"/><path d="M13 6l6 6-6 6"/></svg>',
  person: '<svg viewBox="0 0 24 24"><circle cx="12" cy="8" r="4"/><path d="M4 21c1-4 4.5-6 8-6s7 2 8 6"/></svg>',
  provider: '<svg viewBox="0 0 24 24"><path d="M3 9l9-5 9 5"/><path d="M5 9v9M10 9v9M14 9v9M19 9v9M3 20h18"/></svg>',
};

async function api(path) {
  const r = await fetch(path);
  if (!r.ok) throw new Error(`${r.status} ${r.statusText}`);
  return r.json();
}

/* ---------------------------------------------------------------- routing */
function setNav(name) {
  document.querySelectorAll("[data-nav]").forEach((a) => a.classList.toggle("active", a.dataset.nav === name));
}
async function route() {
  const hash = decodeURIComponent(location.hash.replace(/^#\/?/, ""));
  const [page, ...rest] = hash.split("/");
  const arg = rest.join("/");
  window.scrollTo(0, 0);
  if (page === "cases" && arg) return showCase(arg);
  if (page === "cases") return showCases();
  if (page === "q" && arg) return runQuery(arg);
  return showHome();
}
window.addEventListener("hashchange", route);
const go = (path) => { location.hash = path; };

/* ------------------------------------------------------------------- home */
function searchBox(value = "") {
  return `
    <form class="search" id="search-form" autocomplete="off">
      <input id="q" placeholder="e.g. TXN111696, HB4950990174, INV-20045, 1299.00 or a customer name"
             value="${esc(value)}" aria-label="Search for a payment">
      <button class="btn" type="submit">Investigate</button>
    </form>
    <div class="hint">Paste a transaction ID, a provider reference (<code>HB…</code>, <code>ch_…</code>,
      <code>MW…</code>, <code>po_…</code>), an invoice number, an amount or a name.</div>`;
}
function bindSearch() {
  const f = document.getElementById("search-form");
  f.addEventListener("submit", (e) => {
    e.preventDefault();
    const q = document.getElementById("q").value.trim();
    if (q) go("/q/" + encodeURIComponent(q));
  });
}
function showHome() {
  setNav("investigate");
  const shortcuts = state.meta?.shortcuts || [];
  $main.innerHTML = `
    <div class="page-head">
      <h1>Where's my money?</h1>
      <p>The agent checks your books, Harbor Bank, Gatewise and MoWallet, and tells you what happened.</p>
    </div>
    ${searchBox()}
    <section class="shortcuts">
      <h2>Demo cases</h2>
      <div class="muted small">Real situations planted in the demo world. Click one to investigate it.</div>
      <div class="shortcut-grid">
        ${shortcuts.map((s) => `
          <button class="shortcut" data-q="${esc(s.txn_id)}">
            <div class="t">${esc(s.title)}</div>
            <div class="s">${esc(s.story)}</div>
            <div class="id">${esc(s.txn_id)}</div>
          </button>`).join("")}
      </div>
    </section>`;
  bindSearch();
  document.querySelectorAll(".shortcut").forEach((b) =>
    b.addEventListener("click", () => go("/q/" + encodeURIComponent(b.dataset.q))));
  document.getElementById("q").focus();
}

/* ------------------------------------------------------------------ query */
async function runQuery(q) {
  setNav("investigate");
  $main.innerHTML = `${searchBox(q)}<div class="loading"><div class="spinner"></div>
    The agent is investigating…</div>`;
  bindSearch();
  try {
    const [res] = await Promise.all([api("/api/investigate?q=" + encodeURIComponent(q)),
      new Promise((r) => setTimeout(r, 350))]);
    if (res.type === "report") renderReport(res.report, q);
    else if (res.type === "results") renderResults(res, q);
    else $main.innerHTML = `${searchBox(q)}<div class="card empty mt">${esc(res.message)}</div>`;
    bindSearch();
  } catch (err) {
    $main.innerHTML = `${searchBox(q)}<div class="card empty mt">Something went wrong: ${esc(err.message)}</div>`;
    bindSearch();
  }
}

function renderResults(res, q) {
  $main.innerHTML = `
    ${searchBox(q)}
    <div class="card mt">
      <div class="card-pad" style="padding-bottom:0"><div class="card-title">${res.results.length} payments match
        “${esc(q)}” - pick one</div></div>
      <table>
        <thead><tr><th>Transaction</th><th>Date</th><th>Who</th><th>Invoice</th>
          <th class="num-r">Amount</th><th>Where the money is</th></tr></thead>
        <tbody>${res.results.map((r) => `
          <tr class="click" data-q="${esc(r.txn_id)}">
            <td class="mono">${esc(r.txn_id)}</td>
            <td>${when(r.created_at)}</td>
            <td>${r.direction === "out" ? "→ " : "← "}${esc(r.counterparty)}</td>
            <td class="mono">${esc(r.invoice_id)}</td>
            <td class="num-r">${money(r.amount)}</td>
            <td><span class="dot-tone ${r.tone}"></span>${esc(r.location)}</td>
          </tr>`).join("")}
        </tbody>
      </table>
    </div>`;
  document.querySelectorAll("tr[data-q]").forEach((tr) =>
    tr.addEventListener("click", () => go("/q/" + encodeURIComponent(tr.dataset.q))));
}

/* ----------------------------------------------------------------- report */
function renderReport(r, q, opts = {}) {
  const p = r.payment;
  const books = BOOKS[p.books_status] || [p.books_status, "info"];
  const out = p.direction === "out";
  const alerts = r.alerts.filter((a) => a.title !== r.verdict.headline);
  $main.innerHTML = `
    ${opts.fromCase ? `<button class="back" onclick="history.back()">← Back to case history</button>` : searchBox(q)}
    ${opts.fromCase ? `<div class="muted small" style="margin-bottom:10px">Saved investigation from
      ${esc(when(opts.fromCase.opened_at))} (real time) · simulated now was ${esc(when(r.now))}</div>` : ""}
    <div class="card card-pad ${opts.fromCase ? "" : "mt"}">
      <div class="pay-head">
        <div>
          <div class="dir">${out ? "Outgoing payment" : "Incoming payment"} · ${esc(p.rail_name)}</div>
          <div class="amount">${money(p.amount)} <span class="to">${out ? "to" : "from"}
            ${esc(p.counterparty.name)}</span></div>
          <div class="meta">
            <span class="mono">${esc(p.txn_id)}</span>
            <span class="mono">${esc(p.invoice?.id || "")}</span>
            <span>Created ${when(p.created_at)} by ${esc(p.created_by)}</span>
          </div>
          ${p.note ? `<div class="note">Note on file: “${esc(p.note)}”</div>` : ""}
        </div>
        <div class="books">
          <div class="label">Your books say</div>
          <span class="pill ${books[1]}">${esc(books[0])}</span>
        </div>
      </div>
    </div>

    <div class="verdict ${r.verdict.tone} mt">
      <div class="ico">${ICON[r.verdict.tone]}</div>
      <div><h2>${esc(r.verdict.headline)}</h2><p>${esc(r.verdict.detail)}</p></div>
    </div>

    ${alerts.length ? `<div class="stack mt">${alerts.map((a) => `
      <div class="alert ${a.tone}"><b>${esc(a.title)}</b><span>${esc(a.detail)}</span></div>`).join("")}</div>` : ""}

    <div class="grid cols-main mt">
      <div class="card card-pad">
        <div class="card-title">Where is the money right now?</div>
        ${moneyMap(r.location, out)}
        <div class="loc-head">${esc(r.location.headline)}</div>
        <div class="loc-detail">${esc(r.location.detail)}</div>
        ${r.follow.map((f) => `<div class="muted small" style="margin-top:6px">${esc(f)}</div>`).join("")}
      </div>
      <div class="card card-pad">
        <div class="card-title">What to do</div>
        <ol class="actions">${r.actions.map((a, i) => `
          <li class="${a.urgent ? "urgent" : ""}"><span class="num">${i + 1}</span>
            <div><b>${esc(a.title)}</b>${a.detail ? `<div class="d">${esc(a.detail)}</div>` : ""}</div></li>`).join("")}
        </ol>
        ${r.letter ? `<button class="btn letter-btn" id="open-letter">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M3 6h18v12H3z"/><path d="M3 7l9 6 9-6"/></svg>View drafted letter</button>` : ""}
      </div>
    </div>

    <div class="grid cols-main mt">
      <div class="card card-pad">
        <div class="card-title">Journey <span class="muted" style="text-transform:none;letter-spacing:0;
          font-weight:500">across every system</span></div>
        <ol class="timeline">${r.journey.map((j) => `
          <li class="${j.state}">
            <div class="when">${j.at ? when(j.at) : j.state === "late" ? "Overdue" : "Next"}</div>
            <div class="rail"><span class="pt"></span></div>
            <div class="what"><b>${esc(j.title)}</b><span class="sys ${j.system}">${PROVIDER[j.system]}</span>
              ${j.detail ? `<div class="d">${esc(j.detail)}</div>` : ""}</div>
          </li>`).join("")}
        </ol>
      </div>
      <div class="stack">
        ${r.cause ? `<div class="card card-pad cause">
          <div class="card-title">Cause</div>
          <h3>${esc(r.cause.title)}</h3><p>${esc(r.cause.explain)}</p>
          <div class="fix"><b>Fix:</b> ${esc(r.cause.fix)}</div></div>` : ""}
        ${r.timing ? `<div class="card card-pad">
          <div class="card-title">Timing ${timingPill(r.timing)}</div>
          <div>${esc(r.timing.text)}</div></div>` : ""}
        <div class="card card-pad">
          <div class="card-title">Other payments for ${esc(p.invoice?.id || "this invoice")}</div>
          ${r.related.length ? r.related.map((x) => `
            <div style="padding:6px 0;border-bottom:1px dashed var(--line)">
              <a href="#/q/${esc(x.txn_id)}" class="mono">${esc(x.txn_id)}</a>
              <span class="muted">· ${money(x.amount)} · ${when(x.created_at)} · ${esc(x.created_by)}</span>
              <div><span class="dot-tone ${x.tone}"></span>${esc(x.location)}</div>
            </div>`).join("") : `<div class="muted">None - this is the only payment for it.</div>`}
        </div>
      </div>
    </div>

    <div class="card mt">
      <div class="card-pad" style="padding-bottom:0"><div class="card-title">Found in these systems</div></div>
      ${r.records.length ? `<table>
        <thead><tr><th>Provider</th><th>Reference</th><th>What it is</th><th class="num-r">Amount</th>
          <th>Status</th><th>Match</th></tr></thead>
        <tbody>${r.records.map((x) => `
          <tr>
            <td><span class="sys ${x.system}" style="margin:0">${esc(x.provider)}</span></td>
            <td class="mono">${esc(x.ref)}</td>
            <td>${esc(x.label)}<div class="muted small">${when(x.at)}</div></td>
            <td class="num-r">${money(x.amount)}</td>
            <td>${esc(x.status)}</td>
            <td>${x.confidence != null ? `
              <div style="display:flex;align-items:center;gap:8px"><div class="bar"><i style="width:${Math.round(x.confidence * 100)}%"></i></div>
                <b>${Math.round(x.confidence * 100)}%</b></div>
              <ul class="reasons">${x.reasons.map((s) => `<li>${esc(s)}</li>`).join("")}</ul>`
              : `<span class="muted small">Linked by the provider</span>`}</td>
          </tr>`).join("")}
        </tbody></table>`
      : `<div class="card-pad muted">No provider has a record of this payment.</div>`}
    </div>

    <details class="card card-pad mt" open>
      <summary class="card-title" style="margin:0"><span><span class="chev">›</span>
        How the agent worked it out</span><span class="muted" style="text-transform:none;letter-spacing:0;
        font-weight:500">${r.steps.length} steps</span></summary>
      <ol class="steps" style="margin-top:12px">${r.steps.map((s, i) => `
        <li style="animation-delay:${i * 70}ms"><div><b>${esc(s.title)}</b><div class="d">${esc(s.detail)}</div></div></li>`).join("")}
      </ol>
    </details>`;
  state.lastLetter = r.letter;
  const btn = document.getElementById("open-letter");
  if (btn) btn.addEventListener("click", () => openLetter(r.letter));
}

function timingPill(t) {
  const map = { on_track: ["On track", "info"], late: ["Late", "bad"], done: ["Normal", "good"],
    late_done: ["Was slow", "warn"] };
  const [label, tone] = map[t.status] || [t.status, "info"];
  return `<span class="pill ${tone}" style="text-transform:none;letter-spacing:0">${label}</span>`;
}

function moneyMap(loc, out) {
  const icons = out ? ["you", "move", "person"] : ["person", "provider", "you"];
  const flag = loc.back ? "Coming back" : loc.code === "not_arrived" ? "Not seen yet" : "Money is here";
  return `<div class="map ${loc.tone}">${loc.nodes.map((n, i) => `
    <div class="node ${i === loc.position ? "here" : ""}">
      ${i === loc.position ? `<span class="flag">${flag}</span>` : ""}
      <div class="dot">${NODE_ICON[icons[i]]}</div>
      <div class="name">${esc(n)}</div>
    </div>`).join("")}</div>`;
}

/* ----------------------------------------------------------------- letter */
const $modal = document.getElementById("modal");
function openLetter(l) {
  document.getElementById("modal-body").innerHTML = `
    <dl class="kv"><dt>To</dt><dd>${esc(l.to)}</dd><dt>Subject</dt><dd><b>${esc(l.subject)}</b></dd></dl>
    <pre>${esc(l.body)}</pre>`;
  $modal.hidden = false;
}
$modal.addEventListener("click", (e) => {
  if (e.target === $modal || e.target.hasAttribute("data-close")) $modal.hidden = true;
});
document.addEventListener("keydown", (e) => { if (e.key === "Escape") $modal.hidden = true; });
document.getElementById("copy-letter").addEventListener("click", async (e) => {
  const l = state.lastLetter;
  if (!l) return;
  await navigator.clipboard.writeText(`To: ${l.to}\nSubject: ${l.subject}\n\n${l.body}`);
  e.target.textContent = "Copied ✓";
  setTimeout(() => (e.target.textContent = "Copy text"), 1500);
});

/* ------------------------------------------------------------------ cases */
async function showCases() {
  setNav("cases");
  $main.innerHTML = `<div class="page-head"><h1>Case history</h1>
    <p>Every investigation is saved here, exactly as the agent saw it at the time.</p></div>
    <div class="loading"><div class="spinner"></div>Loading…</div>`;
  const rows = await api("/api/cases");
  $main.querySelector(".loading").outerHTML = rows.length ? `
    <div class="card"><table>
      <thead><tr><th>Opened</th><th>Searched for</th><th>Payment</th><th class="num-r">Amount</th>
        <th>Verdict</th></tr></thead>
      <tbody>${rows.map((c) => `
        <tr class="click" data-id="${c.id}">
          <td>${when(c.opened_at)}</td>
          <td>${esc(c.query)}</td>
          <td><span class="mono">${esc(c.txn_id)}</span><div class="muted small">${c.direction === "out" ? "→" : "←"}
            ${esc(c.counterparty)}</div></td>
          <td class="num-r">${money(c.amount)}</td>
          <td><span class="dot-tone ${c.tone}"></span>${esc(c.headline)}
            <div class="muted small">${esc(c.location)}</div></td>
        </tr>`).join("")}
      </tbody></table></div>`
    : `<div class="card empty">No investigations yet. <a href="#/">Investigate a payment</a> to start.</div>`;
  document.querySelectorAll("tr[data-id]").forEach((tr) =>
    tr.addEventListener("click", () => go("/cases/" + tr.dataset.id)));
}
async function showCase(id) {
  setNav("cases");
  const c = await api("/api/cases/" + id);
  renderReport(c.report, c.query, { fromCase: c });
}

/* ------------------------------------------------------------------- boot */
(async function boot() {
  state.meta = await api("/api/meta");
  document.getElementById("business").textContent = state.meta.business;
  document.getElementById("now").textContent = when(state.meta.now);
  route();
})();
