/* Offline FoodOps · panel operatora (T41). Bez bibliotek i bez sieci: tylko nasz lokalny serwer na 127.0.0.1. */
"use strict";

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const key = () => (crypto.randomUUID ? crypto.randomUUID() : String(Date.now()) + Math.random());
const nm = (s) => String(s ?? "").replace(/\s*\(DEMO\)/g, "");
const n = (x) => (x == null ? "—" : Number.isInteger(x) ? String(x) : String(Math.round(x * 10) / 10).replace(".", ","));
const plural = (k, one, few, many) => {
  const a = Math.abs(k), d = a % 10, t = a % 100;
  if (a === 1) return one;
  return d >= 2 && d <= 4 && (t < 12 || t > 14) ? few : many;
};
const ic = (id, cls = "ic") => `<svg class="${cls}"><use href="#i-${id}"/></svg>`;
const pill = (cls, text) => `<span class="pill ${cls}">${esc(text)}</span>`;
const prio = (p) => (p ? `<span class="prio ${p === 1 ? "p1" : ""}">P${p}</span>` : "");

let S = null;                 // ostatni stan z serwera
let view = "sytuacja";
const picked = new Set();     // odhaczone pozycje kompletacji (tylko w tej karcie przeglądarki)

async function api(path, body) {
  const opt = body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json", "X-FoodOps": "1" }, body: JSON.stringify(body),
  };
  let res;
  try {
    res = await fetch(path, opt);
  } catch (e) {
    throw new Error("Panel nie odpowiada. Czy okno z „python -m foodops.web” jest nadal otwarte?");
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok || data.ok === false) throw new Error(data.message || `Błąd ${res.status}`);
  return data;
}

function toast(text, bad = false) {
  const t = document.createElement("div");
  t.className = "toast" + (bad ? " bad" : "");
  t.innerHTML = `${ic(bad ? "alert" : "check")}<span>${esc(text)}</span>`;
  $("#toasts").appendChild(t);
  setTimeout(() => t.remove(), bad ? 8000 : 4500);
}

// ------------------------------------------------------------ stan i nawigacja

const VIEWS = {
  sytuacja: { title: "Sytuacja", render: renderSytuacja },
  kursy: { title: "Kursy", render: renderKursy },
  kompletacja: { title: "Kompletacja", render: renderKompletacja },
  magazyn: { title: "Magazyn", render: renderMagazyn },
};

async function refresh() {
  try {
    S = await api("/api/stan");
  } catch (e) {
    $("#view").innerHTML = `<div class="err">${esc(e.message)}</div>`;
    return;
  }
  render();
}

function route() {
  const h = location.hash.slice(1);
  view = VIEWS[h] ? h : "sytuacja";
  if (S) render();
}

function render() {
  $$("#nav a").forEach((a) => a.classList.toggle("on", a.dataset.view === view));
  $("#page-title").textContent = VIEWS[view].title;
  renderChrome();
  renderIncident();
  $("#view").innerHTML = VIEWS[view].render();
  bindView();
}

const unsaved = () => !S.draft_same_as_saved && !S.draft.violations.length;
const nextV = () => (S.saved_version || 0) + 1;

function renderChrome() {
  const d = S.draft;
  const sub = {
    sytuacja: `plan na ${d.horizon_h} h · do ${d.until}`,
    kursy: `${d.counts.trips} ${plural(d.counts.trips, "kurs", "kursy", "kursów")} · ${d.created}–${d.until}`,
    kompletacja: `${d.picks.length} ${plural(d.picks.length, "pozycja", "pozycje", "pozycji")} do wydania, według stref`,
    magazyn: `${S.zones.length} stref · ${S.vehicles.length} pojazdy`,
  }[view];
  $("#page-sub").textContent = sub;
  const old = S.data_age_min >= 60;
  $("#fresh").className = "fresh" + (old ? " old" : "");
  $("#fresh").innerHTML = `${ic("clock")}Dane WMS z ${esc(S.data_as_of)} · ${S.data_age_min} min temu`;
  $("#tb-action").innerHTML = unsaved()
    ? `<button class="btn btn-primary" type="button" data-save>${ic("check")}Zatwierdź plan v${nextV()}</button>`
    : (S.saved_version ? pill("green", `Plan v${S.saved_version} zapisany ${S.saved_at}`) : "");

  const alarms = S.alarms.filter((a) => a.level === "alarm").length;
  const badge = (id, val, cls = "") => { const b = $(id); b.textContent = val || ""; b.className = "badge " + cls; };
  badge("#b-sytuacja", S.alarms.length, alarms ? "red" : "amber");
  badge("#b-kursy", d.counts.trips);
  badge("#b-kompletacja", d.picks.length - d.picks.filter((p) => picked.has(pickKey(p))).length);
  badge("#b-magazyn", d.holds.length, d.holds.length ? "amber" : "");
}

function renderIncident() {
  const box = $("#incident");
  const d = S.draft;
  box.innerHTML = S.alarms.map((a) => {
    const red = a.level === "alarm";
    const [since, by] = a.detail.split(" · ");
    const stats = red ? [
      a.held ? `<span class="inc-stat"><b>${a.held}</b>${plural(a.held, "partia wstrzymana", "partie wstrzymane", "partii wstrzymanych")}</span>` : "",
      d.counts.shortages ? `<span class="inc-stat"><b>${d.counts.shortages}</b>${plural(d.counts.shortages, "potrzeba bez pokrycia", "potrzeby bez pokrycia", "potrzeb bez pokrycia")}</span>` : "",
    ].join("") : "";
    const act = red && view !== "magazyn" ? `<a class="btn btn-on-red" href="#magazyn">Wstrzymane partie${ic("arrow")}</a>` : "";
    return `<div class="incident ${red ? "" : "warn"}" role="${red ? "alert" : "status"}">
      <div class="inc-icon">${ic(red ? "thermo" : "alert")}</div>
      <div><div class="inc-kicker">${red ? "Alarm" : "Ostrzeżenie"} · ${esc(since || "")}</div>
        <div class="inc-title">${esc(a.title)}</div>
        ${by ? `<div class="inc-meta">${esc(by)}</div>` : ""}</div>
      <div class="inc-stats">${stats}${act}</div>
    </div>`;
  }).join("");
}

// ------------------------------------------------------------ widok: Sytuacja

function renderSytuacja() {
  return `<div class="stack">
    <div>
      <h2 class="sec-title">Co się stało? Zgłoś jednym kliknięciem</h2>
      <div class="actions">
        <button class="act red" type="button" data-flow="zone_failure"><span class="act-ic">${ic("thermo")}</span><div><b>Awaria chłodni</b><span>strefa przestała chłodzić</span></div><kbd>1</kbd></button>
        <button class="act" type="button" data-flow="vehicle_unavailable"><span class="act-ic">${ic("truck")}</span><div><b>Pojazd niedostępny</b><span>auto nie może jechać</span></div><kbd>2</kbd></button>
        <button class="act" type="button" data-flow="route_closed"><span class="act-ic">${ic("road")}</span><div><b>Droga zamknięta</b><span>nie dojedziemy do odbiorcy</span></div><kbd>3</kbd></button>
        <button class="act navy" type="button" data-flow="request"><span class="act-ic">${ic("plus")}</span><div><b>Nowe zgłoszenie</b><span>odbiorca potrzebuje więcej</span></div><kbd>4</kbd></button>
      </div>
    </div>
    ${decision()}
    <div class="grid g-main">
      <div class="stack">${impact()}${shortagesCard()}</div>
      <div class="stack">${zonesMini()}${vehiclesMini()}</div>
    </div>
  </div>`;
}

function decision() {
  const d = S.draft, c = S.changes, saved = S.saved;
  const delta = (now, before, worseIfUp) => {
    if (!saved || before == null || now === before) return "";
    const diff = now - before, bad = worseIfUp ? diff > 0 : diff < 0;
    return `<span class="delta ${bad ? "bad" : "good"}">${diff > 0 ? "+" : "−"}${Math.abs(diff)}</span>`;
  };
  const sc = saved ? saved.counts : null;
  const pct = d.counts.requests ? Math.round((d.counts.covered / d.counts.requests) * 100) : 100;
  const kpis = `<div class="kpis">
    <div class="kpi"><div class="kpi-l">Kursy do wyjazdu</div><div class="kpi-v">${d.counts.trips}${delta(d.counts.trips, sc?.trips, false)}</div></div>
    <div class="kpi"><div class="kpi-l">Zgłoszenia pokryte w całości</div><div class="kpi-v">${d.counts.covered}<small> / ${d.counts.requests}</small>${delta(d.counts.covered, sc?.covered, false)}</div><div class="bar"><i style="width:${pct}%"></i></div></div>
    <div class="kpi"><div class="kpi-l">Potrzeby bez pokrycia</div><div class="kpi-v ${d.counts.shortages ? "red" : ""}">${d.counts.shortages}${delta(d.counts.shortages, sc?.shortages, true)}</div></div>
    <div class="kpi"><div class="kpi-l">Partie wstrzymane</div><div class="kpi-v ${d.counts.holds ? "amber" : ""}">${d.counts.holds}${delta(d.counts.holds, sc?.holds, true)}</div></div>
  </div>`;
  if (d.violations.length) {
    return `<div class="decision"><div><div class="dec-kicker">${ic("alert")}Plan zablokowany</div>
      <div class="dec-title">Tego planu nie wolno zapisać</div><div class="dec-text">${d.violations.map(esc).join("; ")}</div></div>${kpis}</div>`;
  }
  if (!unsaved()) {
    return `<div class="decision done"><div><div class="dec-kicker">${ic("check")}Plan aktualny</div>
      <div class="dec-title">Plan v${S.saved_version} obowiązuje</div>
      <div class="dec-text">Zapisany o ${esc(S.saved_at)}. Gdy coś się zmieni, zgłoś to przyciskiem powyżej, a plan przeliczy się sam.</div></div>
      <div class="dec-btns"><a class="btn btn-secondary" href="#kursy">${ic("route")}Kursy</a><a class="btn btn-secondary" href="#kompletacja">${ic("print")}Lista do wydania</a></div>${kpis}</div>`;
  }
  const worse = c.items.filter((i) => i.kind === "worse").length;
  const fresh = c.items.filter((i) => i.kind === "new").length;
  const text = !S.saved_version
    ? "Pierwszy plan po wczytaniu danych. Sprawdź kursy i zatwierdź."
    : [worse && `${worse} ${plural(worse, "odbiorca dostanie", "odbiorców dostanie", "odbiorców dostanie")} mniej niż w v${S.saved_version}`,
      fresh && `${fresh} ${plural(fresh, "nowe zgłoszenie", "nowe zgłoszenia", "nowych zgłoszeń")}`,
      c.new_holds && `${c.new_holds} ${plural(c.new_holds, "nowa partia wstrzymana", "nowe partie wstrzymane", "nowych partii wstrzymanych")}`]
      .filter(Boolean).join(" · ") || `Projekt różni się od v${S.saved_version}.`;
  return `<div class="decision"><div><div class="dec-kicker">${ic("clock")}Czeka na Twoją decyzję</div>
    <div class="dec-title">${S.saved_version ? `Nowy projekt planu (v${nextV()})` : "Projekt pierwszego planu"}</div>
    <div class="dec-text">${esc(text)}. Zapis nie zmienia stanu magazynu.</div></div>
    <div class="dec-btns"><button class="btn btn-primary btn-lg" type="button" data-save>${ic("check")}Zatwierdź plan v${nextV()}</button></div>${kpis}</div>`;
}

function impact() {
  const c = S.changes;
  if (!c.from || S.draft_same_as_saved) return "";
  const label = { worse: ["red", "mniej"], new: ["navy", "nowe"], better: ["green", "więcej"], moved: ["grey", "zmiana"] };
  const rows = c.items.map((i) => `<tr>
    <td>${pill(...label[i.kind])}</td>
    <td><span class="who">${esc(nm(i.who))}</span>${prio(i.priority)}<span class="sub">${esc(i.what)}</span></td>
    <td>${i.kind === "new" ? "" : `<span class="strike">${esc(i.before)}</span><br>`}<b>${esc(i.after)}</b>${i.short_after ? `<span class="sub" style="color:var(--red-700)">brakuje ${esc(i.short_after)}</span>` : ""}</td>
    <td class="goods">${esc(nm(i.reason))}</td></tr>`).join("");
  return `<section class="card">
    <div class="card-h"><h3>Wpływ na odbiorców</h3><span class="t3">względem v${c.from}</span>
      <span class="right"><span class="count ${c.items.some((i) => i.kind === "worse") ? "red" : ""}">${c.items.length}</span></span></div>
    ${rows ? `<table class="tbl"><thead><tr><th style="width:90px">Zmiana</th><th>Odbiorca</th><th>Dostanie</th><th>Dlaczego</th></tr></thead><tbody>${rows}</tbody></table>`
      : `<div class="empty">Bez zmian dla odbiorców.</div>`}
    <details class="engine"><summary>Wszystkie zmiany z silnika planu (${c.engine.length})</summary>
      <ul>${c.engine.map((e) => `<li><span class="mono">${esc(e.what)}</span>: ${esc(e.before || "—")} → ${esc(e.after || "—")} · ${esc(e.reason)}</li>`).join("")}</ul></details>
  </section>`;
}

function shortagesCard() {
  const d = S.draft;
  const rows = d.shortages.map((s) => `<tr>
    <td><span class="who">${esc(nm(s.who))}</span>${prio(s.priority)}<span class="sub">${esc(s.what)}</span></td>
    <td class="r" style="color:var(--red-700);font-weight:650">${esc(s.qty)}</td>
    <td class="r">${esc(s.due)}</td>
    <td>${pill("red", s.reason)}<span class="sub">${esc(s.reason_text)}</span></td></tr>`).join("");
  const unconf = d.unconfirmed.map((u) => `<tr>
    <td><span class="who">${esc(nm(u.who) || u.subject)}</span></td><td class="r">—</td><td class="r">—</td>
    <td>${pill("amber", "do potwierdzenia")}<span class="sub">${esc(u.subject)} Brakuje: ${esc(u.missing)}.</span></td></tr>`).join("");
  return `<section class="card">
    <div class="card-h"><h3>Czego nie pokryjemy</h3><span class="t3">najpierw najwyższy priorytet</span>
      <span class="right"><span class="count ${d.shortages.length ? "red" : ""}">${d.shortages.length + d.unconfirmed.length}</span></span></div>
    ${rows || unconf ? `<table class="tbl"><thead><tr><th>Odbiorca</th><th class="r">Brakuje</th><th class="r">Termin</th><th>Powód</th></tr></thead><tbody>${rows}${unconf}</tbody></table>`
      : `<div class="empty">${ic("check")} Wszystkie zgłoszenia pokryte.</div>`}
  </section>`;
}

function zonesMini() {
  return `<section class="card"><div class="card-h"><h3>Strefy</h3><span class="right"><a class="btn btn-ghost" href="#magazyn">Szczegóły${ic("arrow")}</a></span></div>
    ${S.zones.map((z) => `<div class="mini-row">
      <span class="zone-dot ${z.failed || z.too_warm ? "bad" : ""}"></span>
      <div class="grow"><b>${esc(z.id)}</b><span class="t3">${z.failed ? `awaria od ${esc(z.since)}${z.held ? ` · ${z.held} wstrzym.` : ""}` : `${esc(z.type)} · ${z.lots} ${plural(z.lots, "partia", "partie", "partii")}`}</span></div>
      <span class="temp ${z.failed || z.too_warm ? "bad" : ""}">${z.cooled && z.temp != null ? `${n(z.temp)} °C` : "—"}</span></div>`).join("")}
  </section>`;
}

function vehiclesMini() {
  return `<section class="card"><div class="card-h"><h3>Pojazdy</h3></div>
    ${S.vehicles.map((v) => `<div class="mini-row">
      <span class="zone-dot ${v.off ? "off" : ""}"></span>
      <div class="grow"><b>${esc(v.id)}</b><span class="t3">${v.refrigerated ? "z chłodnią" : "bez chłodzenia"} · ${n(v.capacity_kg)} kg</span></div>
      ${v.off ? pill("amber", "niedostępny") : `<span class="t3">${esc(v.from)}–${esc(v.to)}</span>`}</div>`).join("")}
  </section>`;
}

// ------------------------------------------------------------ widok: Kursy

function renderKursy() {
  const d = S.draft;
  if (!d.trips.length) return `<div class="card empty">Brak kursów w tym planie.</div>`;
  const t0 = new Date(d.start_iso).getTime(), t1 = new Date(d.end_iso).getTime();
  const pos = (iso) => Math.max(0, Math.min(100, ((new Date(iso).getTime() - t0) / (t1 - t0)) * 100));
  const ticks = [];
  const first = new Date(t0); first.setMinutes(0, 0, 0);
  for (let t = first.getTime() + 3600e3; t < t1; t += 2 * 3600e3) {
    ticks.push({ p: ((t - t0) / (t1 - t0)) * 100, l: `${String(new Date(t).getHours()).padStart(2, "0")}:00` });
  }
  const grid = ticks.map((t) => `<i class="tl-grid" style="left:${t.p}%"></i>`).join("");
  const nowP = pos(S.now);
  const lanes = S.vehicles.map((v) => {
    const trips = d.trips.filter((t) => t.vehicle === v.id);
    const bars = v.off ? `<div class="tl-off">Niedostępny</div>` : trips.map((t) => {
      const l = pos(t.depart_iso), w = Math.max(pos(t.return_iso) - l, 6);
      return `<div class="tl-trip ${t.priority === 1 ? "p1" : ""}" style="left:${l}%;width:${w}%" title="${esc(t.label)} · ${esc(nm(t.recipient))} · ${esc(t.depart)}–${esc(t.return)}">
        <b>${esc(t.label)} · ${esc(nm(t.recipient))}</b><span>${esc(t.depart)}–${esc(t.return)}</span></div>`;
    }).join("");
    return `<div class="tl-lane"><div class="tl-veh"><b>${esc(v.id)}</b><span>${v.refrigerated ? "z chłodnią" : "bez chłodzenia"} · ${n(v.capacity_kg)} kg</span></div>
      <div class="tl-track">${grid}${bars}${nowP >= 0 && nowP < 100 ? `<i class="tl-now" style="left:${nowP}%"></i>` : ""}</div></div>`;
  }).join("");
  return `<div class="stack">
    <section class="card"><div class="card-h"><h3>Harmonogram</h3><span class="t3">${esc(d.created)}–${esc(d.until)} · drogi wg lokalnego wykazu</span>
      <span class="right">${unsaved() ? pill("amber", "projekt, niezapisany") : pill("green", `plan v${S.saved_version}`)}</span></div>
      <div class="timeline"><div class="tl-scale">${ticks.map((t) => `<span style="left:${t.p}%">${t.l}</span>`).join("")}</div>${lanes}</div>
    </section>
    <div class="trips">${d.trips.map(tripCard).join("")}</div>
  </div>`;
}

function meter(label, used, max, unit) {
  if (!max) return `<div><div class="l">${label}</div><div class="v">${n(used)} ${unit}</div></div>`;
  const pct = Math.min(100, Math.round((used / max) * 100));
  return `<div><div class="l">${label}</div><div class="v">${n(used)} <small>/ ${n(max)} ${unit}</small></div>
    <div class="bar ${pct > 85 ? "hi" : ""}"><i style="width:${pct}%"></i></div></div>`;
}

function tripCard(t) {
  return `<article class="card">
    <div class="trip-h"><div class="trip-k ${t.priority === 1 ? "p1" : ""}">${esc(t.label)}</div>
      <div class="grow"><b>${esc(nm(t.recipient))}</b>${prio(t.priority)}
        <div class="trip-time">${ic("clock")}wyjazd ${esc(t.depart)} · powrót ${esc(t.return)}</div></div>
      <span class="veh-chip">${esc(t.vehicle)}${t.refrigerated ? " · chłodnia" : ""}</span></div>
    <div class="trip-m">${meter("Ładunek", t.load_kg, t.capacity_kg, "kg")}${meter("Paliwo na kurs", t.fuel_needed_l, t.fuel_l, "l")}</div>
    <ul class="trip-lines">${t.lines.map((l) => `<li><span>${esc(l.product)}</span><span class="q">${esc(l.qty)}</span>
      <span class="w"><span class="mono">${esc(l.location)}</span> · partia <span class="mono">${esc(l.lot)}</span></span></li>`).join("")}</ul>
  </article>`;
}

// ------------------------------------------------------------ widok: Kompletacja

const pickKey = (p) => `${p.location}|${p.lot}|${p.trip}|${p.qty}`;
const zoneOf = (loc) => String(loc).split("/")[0];

function groupPicks() {
  const groups = new Map();
  for (const p of S.draft.picks) {
    const z = zoneOf(p.location);
    if (!groups.has(z)) groups.set(z, []);
    groups.get(z).push(p);
  }
  return groups;
}

function renderKompletacja() {
  const d = S.draft;
  const done = d.picks.filter((p) => picked.has(pickKey(p))).length;
  const pct = d.picks.length ? Math.round((done / d.picks.length) * 100) : 0;
  let rows = "";
  for (const [z, list] of groupPicks()) {
    rows += `<tr class="pick-zone"><td colspan="6">Strefa ${esc(z)} · ${list.length} ${plural(list.length, "pozycja", "pozycje", "pozycji")}</td></tr>`;
    rows += list.map((p) => {
      const k = pickKey(p);
      return `<tr class="${picked.has(k) ? "done" : ""}">
        <td style="width:40px"><button class="box" type="button" data-pick="${esc(k)}" aria-label="Odhacz">${ic("check")}</button></td>
        <td class="mono">${esc(p.location)}</td><td class="prod"><b>${esc(p.product)}</b></td>
        <td class="r"><b>${esc(p.qty)}</b></td><td class="mono">${esc(p.lot)}</td>
        <td>${esc(p.trip)} · ${esc(nm(p.to))}</td></tr>`;
    }).join("");
  }
  return `<section class="card">
    <div class="card-h"><h3>Lista kompletacyjna</h3><span class="t3">${unsaved() ? `projekt v${nextV()}, niezapisany` : `plan v${S.saved_version}`}</span>
      <span class="right"><span class="progress">${done} z ${d.picks.length}<span class="bar"><i style="width:${pct}%"></i></span></span>
      <button class="btn btn-secondary" type="button" id="print">${ic("print")}Drukuj listę</button></span></div>
    ${d.picks.length ? `<table class="tbl"><thead><tr><th></th><th>Miejsce</th><th>Produkt</th><th class="r">Ilość</th><th>Partia</th><th>Kurs i odbiorca</th></tr></thead><tbody>${rows}</tbody></table>`
      : `<div class="empty">Nic do wydania w tym planie.</div>`}
    ${d.holds.length ? `<div class="foot-note">${ic("alert")}<span>${d.holds.length} ${plural(d.holds.length, "partia jest wstrzymana", "partie są wstrzymane", "partii jest wstrzymanych")} i nie trafia na listę. Nie wydawać bez decyzji kierownika.</span></div>` : ""}
  </section>`;
}

function buildPrint() {
  const d = S.draft;
  const now = new Date(S.now);
  const date = now.toLocaleDateString("pl-PL", { day: "numeric", month: "long", year: "numeric" });
  let rows = "", no = 0;
  for (const [z, list] of groupPicks()) {
    rows += `<tr class="z"><td colspan="7">Strefa ${esc(z)}</td></tr>`;
    rows += list.map((p) => `<tr><td><span class="sq"></span></td><td>${++no}</td><td class="m">${esc(p.location)}</td>
      <td><b>${esc(p.product)}</b></td><td class="r">${esc(p.qty)}</td><td class="m">${esc(p.lot)}</td><td>${esc(p.trip)} · ${esc(nm(p.to))}</td></tr>`).join("");
  }
  const ver = unsaved() ? `projekt v${nextV()} (niezapisany)` : `plan v${S.saved_version}`;
  $("#print-doc").innerHTML = `
    <div class="pd-head"><svg viewBox="0 0 40 40"><use href="#logo"/></svg>
      <div><div class="brand">Offline FoodOps · Magazyn Północ (DEMO)</div><h1>Lista kompletacyjna</h1></div>
      <div class="meta">${esc(date)}, ${esc(S.now_hm)}<br>${esc(ver)}<br>horyzont ${esc(d.created)}–${esc(d.until)}</div></div>
    <div class="pd-info"><span><b>${d.picks.length}</b> ${plural(d.picks.length, "pozycja", "pozycje", "pozycji")}</span>
      <span><b>${d.counts.trips}</b> ${plural(d.counts.trips, "kurs", "kursy", "kursów")}: ${d.trips.map((t) => `${esc(t.label)} ${esc(t.vehicle)} ${esc(t.depart)}`).join(", ")}</span>
      <span>dane WMS z ${esc(S.data_as_of)}</span></div>
    ${d.holds.length ? `<div class="pd-alert"><b>Uwaga:</b> ${d.holds.length} ${plural(d.holds.length, "partia wstrzymana", "partie wstrzymane", "partii wstrzymanych")} (${d.holds.map((h) => esc(h.lot)).join(", ")}). Nie wydawać bez decyzji kierownika${d.hold_sources.length ? `, wg ${esc(d.hold_sources.join(", "))}` : ""}.</div>` : ""}
    <table class="pd"><thead><tr><th style="width:18px"></th><th style="width:22px">#</th><th>Miejsce</th><th>Produkt</th><th class="r">Ilość</th><th>Partia</th><th>Kurs · odbiorca</th></tr></thead><tbody>${rows}</tbody></table>
    <div class="pd-sign"><div>Skompletował(a), godzina</div><div>Sprawdził(a)</div><div>Wydano kierowcy</div></div>
    <div class="pd-foot">Wydruk z lokalnego panelu Offline FoodOps (bez internetu). Liczby z silnika planu, nie z modelu językowego.</div>`;
}

// ------------------------------------------------------------ widok: Magazyn

function spark(z) {
  const pts = z.series.slice(-24);
  if (pts.length < 2 || z.max == null) return "";
  const vals = pts.map((p) => p.v).concat([z.max, z.min ?? z.max]);
  const lo = Math.min(...vals) - 0.5, hi = Math.max(...vals) + 0.5;
  const W = 220, H = 48;
  const x = (i) => (i / (pts.length - 1)) * W, y = (v) => H - ((v - lo) / (hi - lo)) * H;
  const line = pts.map((p, i) => `${x(i).toFixed(1)},${y(p.v).toFixed(1)}`).join(" ");
  const bad = z.failed || z.too_warm;
  const last = pts[pts.length - 1];
  return `<svg class="spark" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="Temperatura ${esc(z.id)}: ostatnie pomiary">
    <line x1="0" x2="${W}" y1="${y(z.max)}" y2="${y(z.max)}" stroke="#C9432D" stroke-width="1" stroke-dasharray="3 3" opacity=".6" vector-effect="non-scaling-stroke"/>
    <polyline points="${line}" fill="none" stroke="${bad ? "#C9432D" : "#335749"}" stroke-width="2" stroke-linejoin="round" vector-effect="non-scaling-stroke"/>
    <circle cx="${x(pts.length - 1)}" cy="${y(last.v)}" r="3" fill="${bad ? "#C9432D" : "#335749"}"/></svg>
    <div class="t3" style="display:flex;justify-content:space-between"><span>${esc(pts[0].t)}</span><span>maks. ${n(z.max)} °C</span><span>${esc(last.t)}</span></div>`;
}

function renderMagazyn() {
  const d = S.draft;
  const zones = S.zones.map((z) => {
    const bad = z.failed || z.too_warm;
    const st = z.failed ? pill("red", `awaria od ${z.since}`) : z.too_warm ? pill("red", "za ciepło") : pill("green", "działa");
    return `<article class="card zone ${z.failed ? "failed" : ""}">
      <div class="zone-h"><b>${esc(z.id)}</b><span class="t3">${esc(z.type)}</span>${st}</div>
      <div class="zone-t ${bad ? "bad" : ""}">${z.cooled && z.temp != null ? `${n(z.temp)} °C` : "—"}</div>
      <div class="t3">${z.cooled ? `norma ${n(z.min)}…${n(z.max)} °C · ${esc(z.temp_ts || "")} · ${z.temp_src === "pomiar ręczny" ? "pomiar ręczny" : "czujnik"}` : "bez kontroli temperatury"}</div>
      ${z.cooled ? spark(z) : ""}
      <div class="t3" style="margin-top:8px">${z.lots} ${plural(z.lots, "partia", "partie", "partii")} na stanie${z.held ? ` · <b style="color:var(--red-700)">${z.held} wstrzymanych</b>` : ""}</div>
    </article>`;
  }).join("");
  const vehs = S.vehicles.map((v) => {
    const trips = d.trips.filter((t) => t.vehicle === v.id);
    return `<article class="card"><div class="trip-h"><div class="trip-k">${ic("truck")}</div>
      <div class="grow"><b>${esc(v.id)}</b><div class="trip-time">${v.refrigerated ? "z chłodnią" : "bez chłodzenia"} · dostępny ${esc(v.from)}–${esc(v.to)}</div></div>
      ${v.off ? pill("amber", "niedostępny") : pill("green", `${trips.length} ${plural(trips.length, "kurs", "kursy", "kursów")}`)}</div>
      <div class="trip-m"><div><div class="l">Ładowność</div><div class="v">${n(v.capacity_kg)} kg</div></div>
        <div><div class="l">Paliwo (rezerwa)</div><div class="v">${n(v.fuel_l)} l <small>(${n(v.fuel_reserve_l)} l)</small></div></div></div></article>`;
  }).join("");
  const holds = d.holds.map((h) => `<tr><td><b>${esc(h.product)}</b><span class="sub mono">${esc(h.lot)}</span></td>
    <td class="mono">${esc(h.location)}</td><td class="r">${esc(h.qty)}</td><td>${esc(h.measure)}</td>
    <td>${pill("red", h.reason)}</td><td>${h.source ? `<span class="src">${ic("doc")}${esc(h.source)}</span>` : ""}</td></tr>`).join("");
  const excl = d.exclusions.map((e) => `<tr><td><b>${esc(e.product)}</b><span class="sub mono">${esc(e.lot)}</span></td>
    <td>${pill("amber", e.reason || e.code)}</td><td class="goods">${esc(e.reason_text)}</td></tr>`).join("");
  const routes = S.routes.map((r) => `<tr><td><b>${esc(nm(r.to_name))}</b><span class="sub mono">${esc(r.id)}</span></td>
    <td class="r">${n(r.km)} km</td><td class="r">${n(r.min)} min</td><td>${r.closed ? pill("amber", "zamknięta") : pill("green", "przejezdna")}</td></tr>`).join("");
  return `<div class="stack">
    <div><h2 class="sec-title">Strefy magazynu</h2><div class="zones">${zones}</div></div>
    <section class="card"><div class="card-h"><h3>Wstrzymane do oceny</h3><span class="t3">o dopuszczeniu decyduje człowiek, nie system</span>
      <span class="right"><span class="count ${d.holds.length ? "red" : ""}">${d.holds.length}</span></span></div>
      ${holds ? `<table class="tbl"><thead><tr><th>Partia</th><th>Miejsce</th><th class="r">Ilość</th><th>Ostatni pomiar</th><th>Powód</th><th>Procedura</th></tr></thead><tbody>${holds}</tbody></table>`
        : `<div class="empty">Brak wstrzymanych partii.</div>`}</section>
    ${excl ? `<section class="card"><div class="card-h"><h3>Wyłączone z wydań</h3><span class="right"><span class="count amber">${d.exclusions.length}</span></span></div>
      <table class="tbl"><thead><tr><th>Partia</th><th>Powód</th><th>Szczegóły</th></tr></thead><tbody>${excl}</tbody></table></section>` : ""}
    <div><h2 class="sec-title">Pojazdy</h2><div class="vehs">${vehs}</div></div>
    <section class="card"><div class="card-h"><h3>Trasy</h3><span class="t3">lokalny wykaz dróg</span></div>
      <table class="tbl"><thead><tr><th>Odbiorca</th><th class="r">Dystans</th><th class="r">Czas</th><th>Stan</th></tr></thead><tbody>${routes}</tbody></table></section>
  </div>`;
}

// ------------------------------------------------------------ akcje w widokach

function bindView() {
  $$("[data-flow]").forEach((b) => (b.onclick = () => openFlow(b.dataset.flow)));
  $$("[data-save]").forEach((b) => (b.onclick = () => savePlan(b)));
  $$("[data-pick]").forEach((b) => (b.onclick = () => {
    const k = b.dataset.pick;
    picked.has(k) ? picked.delete(k) : picked.add(k);
    render();
  }));
  const pr = $("#print");
  if (pr) pr.onclick = () => { buildPrint(); window.print(); };
}

async function savePlan(btn) {
  $$("[data-save]").forEach((b) => (b.disabled = true));
  try {
    const r = await api("/api/plan/zapisz", { draft_id: S.draft.draft_id });
    toast(r.message);
  } catch (e) {
    toast(e.message, true);
  }
  await refresh();
}

// ------------------------------------------------------------ okno zdarzenia

const FLOW = {
  zone_failure: { title: "Awaria chłodni", ask: "Która strefa przestała chłodzić?", ic: "thermo", cls: "red" },
  vehicle_unavailable: { title: "Pojazd niedostępny", ask: "Który pojazd nie może jechać?", ic: "truck", cls: "" },
  route_closed: { title: "Droga zamknięta", ask: "Do kogo nie dojedziemy?", ic: "road", cls: "" },
  request: { title: "Nowe zgłoszenie", ask: "Kto, czego, ile i na kiedy?", ic: "plus", cls: "navy" },
};
const dlg = $("#flow");

function sheet(kind, step, body, foot, ask) {
  const f = FLOW[kind];
  dlg.innerHTML = `
    <div class="m-head"><div class="m-ic ${f.cls}">${ic(f.ic)}</div>
      <div><div class="m-step">${esc(step)}</div><h2 id="flow-title">${f.title}</h2><p>${esc(ask || f.ask)}</p></div>
      <button class="icon-btn" type="button" data-close aria-label="Zamknij">${ic("x")}</button></div>
    <div class="m-body">${body}</div>
    <div class="m-foot">${foot}</div>`;
  $$("[data-close]", dlg).forEach((b) => (b.onclick = () => dlg.close()));
  if (!dlg.open) dlg.showModal();
}

function openFlow(kind) {
  if (!S) return;
  if (kind === "request") return requestForm();
  let items;
  if (kind === "zone_failure") {
    items = S.zones.filter((z) => z.cooled).map((z) => ({
      id: z.id, dis: z.failed, title: z.id, big: z.temp == null ? "—" : `${n(z.temp)} °C`,
      sub: z.failed ? "awaria już zgłoszona" : `${z.type} · ${z.lots} ${plural(z.lots, "partia", "partie", "partii")}`,
    }));
  } else if (kind === "vehicle_unavailable") {
    items = S.vehicles.map((v) => ({
      id: v.id, dis: v.off, title: v.id, big: v.refrigerated ? "z chłodnią" : "bez chłodzenia",
      sub: v.off ? "już niedostępny" : `${n(v.capacity_kg)} kg · ${v.from}–${v.to}`,
    }));
  } else {
    items = S.routes.map((r) => ({
      id: r.id, dis: r.closed, title: nm(r.to_name), big: "",
      sub: r.closed ? "już zamknięta" : `${n(r.km)} km · ${n(r.min)} min · trasa ${r.id}`,
    }));
  }
  const body = `<div class="opts">${items.map((i) => `
    <button class="opt" type="button" data-id="${esc(i.id)}" ${i.dis ? "disabled" : ""}>
      <b>${esc(i.title)}</b>${i.big ? `<span class="big">${esc(i.big)}</span>` : ""}<span>${esc(i.sub)}</span></button>`).join("")}</div>`;
  sheet(kind, "Krok 1 z 2", body, `<span class="grow">Wybierz jedną pozycję. Nic jeszcze nie zapisujemy.</span>
    <button class="btn btn-ghost" type="button" data-close>Anuluj</button>`);
  $$(".opt", dlg).forEach((b) => (b.onclick = () => previewFlow(kind, b.dataset.id)));
  dlg.querySelector("[data-close]")?.focus();
}

async function previewFlow(kind, target) {
  let p;
  try {
    p = await api("/api/podglad", { kind, target });
  } catch (e) {
    return toast(e.message, true);
  }
  const k = key();
  const red = kind === "zone_failure";
  const body = `<div class="impact-h ${red ? "red" : ""}">${esc(p.headline)}</div>
    ${p.items.length ? `<div class="impact-list">${p.items.map((i) => {
      const [a, b, ...r] = i.split(" · ");
      return `<div><b>${esc(nm(a))}</b>${b ? `<span>${esc(b)}</span>` : "<span></span>"}<span class="t3 mono">${esc(r.join(" · "))}</span></div>`;
    }).join("")}</div>` : ""}
    ${p.source ? `<div style="margin-top:12px"><span class="src">${ic("doc")}wg procedury ${esc(p.source)}</span></div>` : ""}
    <div id="flow-err"></div>`;
  sheet(kind, "Krok 2 z 2 · sprawdź", body, `<button class="btn btn-ghost" type="button" id="back">Wróć</button>
    <span class="grow">Plan przeliczy się sam. Nową wersję zatwierdzisz osobno.</span>
    <button class="btn ${red ? "btn-danger" : "btn-navy"} btn-lg" type="button" id="go">${esc(p.action)}</button>`,
  "Tak to wpłynie na plan. Potwierdź, jeśli się zgadza.");
  $("#back").onclick = () => openFlow(kind);
  const go = $("#go");
  go.focus();
  go.onclick = async () => {
    go.disabled = true;
    go.textContent = "Zapisuję…";
    try {
      const r = await api("/api/zapis", { kind, target, key: k });
      dlg.close();
      toast(r.duplicate ? r.message : `${r.message} Plan przeliczony: sprawdź wpływ i zatwierdź.`);
      location.hash = "#sytuacja";
      await refresh();
    } catch (e) {
      go.disabled = false;
      go.textContent = p.action;
      $("#flow-err").innerHTML = `<div class="err">${esc(e.message)}</div>`;
    }
  };
}

function requestForm() {
  const f = { recipient: null, group: null, product: null, qty: "", unit: "porcje", due: null, key: key() };
  const groups = [["sucha", "Żywność sucha"], ["chlodzona", "Chłodzona"], ["mrozona", "Mrożona"]];
  const units = ["porcje", "op.", "kg", "l", "szt."];
  const base = new Date(S.now);
  const at = (h, m = 0) => { const d = new Date(base); d.setHours(h, m, 0, 0); return d; };
  const plus = (h) => new Date(base.getTime() + h * 3600e3);
  const p2 = (x) => String(x).padStart(2, "0");
  const iso = (d) => `${d.getFullYear()}-${p2(d.getMonth() + 1)}-${p2(d.getDate())}T${p2(d.getHours())}:${p2(d.getMinutes())}`;
  const hhmm = (d) => `${p2(d.getHours())}:${p2(d.getMinutes())}`;
  const dues = [["za 2 h", plus(2)], ["za 4 h", plus(4)], [`dziś ${hhmm(at(18))}`, at(18)], [`dziś ${hhmm(at(20))}`, at(20)]].filter(([, d]) => d > base);

  const body = `
    <div class="field"><span class="lbl">Odbiorca</span>
      <div class="opts" id="f-rec">${S.recipients.map((r) => `<button class="opt" type="button" data-id="${esc(r.id)}">
        <b>${esc(nm(r.name))}</b><span>priorytet ${r.priority}${r.route ? "" : " · brak trasy w wykazie"}${r.route_closed ? " · droga zamknięta" : ""}</span></button>`).join("")}</div></div>
    <div class="field"><span class="lbl">Czego potrzebuje <span class="hint">grupa albo konkretny produkt</span></span>
      <div class="seg" id="f-grp">${groups.map(([id, l]) => `<button type="button" data-id="${id}">${l}</button>`).join("")}</div>
      <select class="inp" id="f-prod" style="margin-top:10px"><option value="">…albo wybierz konkretny produkt</option>
        ${S.products.map((p) => `<option value="${esc(p.id)}" data-unit="${esc(p.unit)}">${esc(p.name)}</option>`).join("")}</select></div>
    <div class="field"><span class="lbl">Ile</span>
      <div class="row"><input class="inp" id="f-qty" inputmode="decimal" placeholder="80" aria-label="Ilość">
        <div class="seg" id="f-unit">${units.map((u) => `<button type="button" data-id="${u}" aria-pressed="${u === f.unit}">${u}</button>`).join("")}</div></div></div>
    <div class="field"><span class="lbl">Na kiedy</span>
      <div class="row"><div class="seg" id="f-due">${dues.map(([l, d]) => `<button type="button" data-id="${iso(d)}">${l}</button>`).join("")}</div>
        <input class="inp" type="time" id="f-time" aria-label="Inna godzina"></div></div>
    <div class="summary" id="f-sum"></div><div id="flow-err"></div>`;
  sheet("request", "Jeden krok", body, `<button class="btn btn-ghost" type="button" data-close>Anuluj</button>
    <span class="grow">Zgłoszenie dostaje priorytet odbiorcy.</span>
    <button class="btn btn-navy btn-lg" type="button" id="go" disabled>Zapisz i przelicz plan</button>`);

  const pick = (box, id) => $$("button", box).forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.id === id)));
  const update = () => {
    const rec = S.recipients.find((r) => r.id === f.recipient);
    const prod = S.products.find((p) => p.id === f.product);
    const whatTxt = f.group ? { sucha: "żywności suchej", chlodzona: "żywności chłodzonej", mrozona: "żywności mrożonej" }[f.group] : prod?.name;
    const q = Number(String(f.qty).replace(",", "."));
    const ok = rec && (f.group || f.product) && q > 0 && f.unit && f.due;
    const sum = $("#f-sum");
    sum.classList.toggle("ready", !!ok);
    const unitTxt = f.unit === "porcje" && f.qty ? (Number.isInteger(q) ? plural(q, "porcję", "porcje", "porcji") : "porcji") : f.unit;
    sum.innerHTML = `<b>${esc(rec ? nm(rec.name) : "Kto?")}</b> potrzebuje <b>${esc(f.qty || "ile?")} ${esc(unitTxt)}</b>
      ${esc(whatTxt || "czego?")}, termin <b>${esc(f.due ? f.due.slice(11, 16) : "kiedy?")}</b>.`;
    $("#go").disabled = !ok;
  };
  $$(".opt", $("#f-rec")).forEach((b) => (b.onclick = () => { f.recipient = b.dataset.id; pick($("#f-rec"), f.recipient); update(); }));
  $$("button", $("#f-grp")).forEach((b) => (b.onclick = () => {
    f.group = b.dataset.id; f.product = null; $("#f-prod").value = ""; pick($("#f-grp"), f.group); update();
  }));
  $("#f-prod").onchange = (e) => {
    f.product = e.target.value || null; f.group = null; pick($("#f-grp"), "");
    const u = e.target.selectedOptions[0]?.dataset.unit;
    if (u) { f.unit = u; pick($("#f-unit"), u); }
    update();
  };
  $("#f-qty").oninput = (e) => { f.qty = e.target.value.trim(); update(); };
  $$("button", $("#f-unit")).forEach((b) => (b.onclick = () => { f.unit = b.dataset.id; pick($("#f-unit"), f.unit); update(); }));
  $$("button", $("#f-due")).forEach((b) => (b.onclick = () => { f.due = b.dataset.id; $("#f-time").value = ""; pick($("#f-due"), f.due); update(); }));
  $("#f-time").oninput = (e) => {
    if (!e.target.value) return;
    const [h, m] = e.target.value.split(":").map(Number);
    let d = at(h, m);
    if (d <= base) d = new Date(d.getTime() + 24 * 3600e3);
    f.due = iso(d); pick($("#f-due"), ""); update();
  };
  update();
  dlg.querySelector("[data-close]")?.focus();
  $("#go").onclick = async () => {
    const go = $("#go");
    go.disabled = true;
    go.textContent = "Zapisuję…";
    try {
      const r = await api("/api/zapis", {
        type: "request", recipient: f.recipient, group: f.group, product: f.product,
        qty: String(f.qty).replace(",", "."), unit: f.unit, due: f.due, key: f.key,
      });
      dlg.close();
      toast(r.duplicate ? r.message : `${r.message} Plan przeliczony: sprawdź wpływ i zatwierdź.`);
      location.hash = "#sytuacja";
      await refresh();
    } catch (e) {
      go.disabled = false;
      go.textContent = "Zapisz i przelicz plan";
      $("#flow-err").innerHTML = `<div class="err">${esc(e.message)}</div>`;
    }
  };
}

// ------------------------------------------------------------ asystent AI

const chat = $("#chat");
let job = null;

function openAgent() {
  $("#agent").hidden = false;
  $("#ask-text").focus();
  checkModel();
}

async function checkModel() {
  try {
    const m = await api("/api/model");
    $("#model-dot").classList.toggle("on", m.ok);
    const line = $("#model-line");
    line.className = "chip-model " + (m.ok ? "on" : "off");
    line.textContent = m.ok ? `${m.model} · lokalnie` : `${m.model} wyłączony`;
    line.title = m.ok ? "Model działa na tym komputerze" : "Model nie odpowiada. Przyciski panelu działają bez modelu.";
  } catch { /* panel i tak działa */ }
}

function add(html, cls) {
  const el = document.createElement("div");
  if (cls) el.className = cls;
  el.innerHTML = html;
  chat.appendChild(el);
  chat.scrollTop = chat.scrollHeight;
  return el;
}

function answerCard(a) {
  const raw = a.text ? `<details class="ans-raw"><summary>Pełny raport agenta (format 4.2)</summary><pre>${esc(a.text)}</pre></details>` : "";
  const savedList = (a.saved || []).length ? `<p class="t2" style="font-size:.88rem">Zapisano: ${a.saved.map(esc).join(", ")}</p>` : "";
  switch (a.kind) {
    case "error":
      return `<div class="answer"><div class="ans-k red">${ic("alert")}Model nie odpowiedział</div>
        <p>Asystent nie dokończył polecenia${a.error ? ` (${esc(a.error)})` : ""}. Przyciski na ekranie działają bez modelu: użyj ich.</p>${savedList}</div>`;
    case "refused":
      return `<div class="answer"><div class="ans-k amber">${ic("alert")}Poza zakresem</div><p>${esc(a.intro || a.text)}</p></div>`;
    case "question":
      return `<div class="answer"><div class="ans-k navy">${ic("clock")}Potrzebuję jeszcze danych</div><p>${esc(a.intro || a.text)}</p>
        <p class="t3" style="font-size:.86rem">Odpowiedz poniżej albo użyj przycisku „Nowe zgłoszenie”.</p></div>`;
    case "rejected":
      return `<div class="answer"><div class="ans-k">${ic("x")}Odrzucone, nic nie zmieniono</div>
        <p>Nie zgodziłeś się na: <b>${a.rejected.map(esc).join(", ")}</b>. Dane i plan zostały bez zmian.</p>${savedList}</div>`;
    case "plan": {
      const p = a.plan;
      return `<div class="answer"><div class="ans-k ok">${ic("check")}Plan przeliczony</div>
        ${a.intro ? `<p>${esc(a.intro)}</p>` : ""}
        <div class="ans-stats"><div><b>${p.trips}</b><span>${plural(p.trips, "kurs", "kursy", "kursów")}</span></div>
          <div><b style="${p.shortages ? "color:var(--red)" : ""}">${p.shortages}</b><span>bez pokrycia</span></div>
          <div><b>${p.holds}</b><span>wstrzymanych</span></div></div>
        ${savedList}
        <button class="btn btn-secondary" type="button" data-goto="sytuacja">Zobacz wpływ na odbiorców${ic("arrow")}</button>${raw}</div>`;
    }
    case "procedure":
      return `<div class="answer"><div class="ans-k navy">${ic("doc")}Procedura · dosłowny cytat</div>
        ${a.procedures.map((p) => `<div class="quote">${esc(p.text)}</div>
          <span class="src">${ic("doc")}${esc(p.id)} v${esc(p.version)} · ${esc(p.section)} · ${esc(p.file)}:${esc(p.line)}</span>`).join("")}${raw}</div>`;
    default:
      return `<div class="answer"><p>${esc(a.intro || a.text)}</p>${savedList}</div>`;
  }
}

async function ask(text) {
  if (!text.trim() || job) return;
  $("#dr-intro").hidden = true;
  add(esc(text), "msg-me");
  const turn = add(`<ul class="steps"></ul><div class="thinking"><span class="spin"></span>Asystent pracuje (model lokalny, do 2–3 min)…</div>`, "turn");
  $("#ask-text").value = "";
  $("#ask-send").disabled = true;
  try {
    job = (await api("/api/agent", { text })).job;
  } catch (e) {
    turn.innerHTML = `<div class="answer"><div class="ans-k red">${ic("alert")}Nie wysłano</div><p>${esc(e.message)}</p></div>`;
    $("#ask-send").disabled = false;
    return;
  }
  let since = 0;
  const rows = {};
  const list = $(".steps", turn);
  const think = $(".thinking", turn);
  while (true) {
    let r;
    try {
      r = await api(`/api/agent/${job}?od=${since}`);
    } catch (e) {
      think.innerHTML = `<span style="color:var(--red-700)">${esc(e.message)}</span>`;
      break;
    }
    for (const ev of r.events) {
      since = ev.n + 1;
      if (ev.kind === "step") {
        const dot = ev.state === "running" ? `<span class="step-dot"><span class="spin"></span></span>`
          : `<span class="step-dot ${ev.state === "done" ? "ok" : "bad"}">${ic(ev.state === "done" ? "check" : "x")}</span>`;
        if (!rows[ev.id]) { rows[ev.id] = document.createElement("li"); list.appendChild(rows[ev.id]); }
        rows[ev.id].innerHTML = `${dot}<b>${esc(ev.title)}</b>${ev.summary ? `<span class="s">${esc(ev.summary)}</span>` : ""}`;
      } else if (ev.kind === "approval") {
        const card = document.createElement("div");
        card.className = "ask-card";
        card.innerHTML = `<div class="k">Potrzebna Twoja zgoda</div><p><b>${esc(ev.title)}</b><br>${esc(ev.preview)}</p>
          <div class="row"><button class="btn btn-primary" type="button" data-ok="1">${ic("check")}Zapisz</button>
          <button class="btn btn-secondary" type="button" data-ok="0">Odrzuć</button></div>`;
        turn.insertBefore(card, think);
        $$("button", card).forEach((b) => (b.onclick = async () => {
          const ok = b.dataset.ok === "1";
          $$("button", card).forEach((x) => (x.disabled = true));
          try { await api("/api/agent/zgoda", { job, ok }); } catch (e) { toast(e.message, true); }
          card.classList.add(ok ? "ok" : "no");
          $(".row", card).outerHTML = `<div class="res">${ic(ok ? "check" : "x")}${ok ? "Zapisano za Twoją zgodą." : "Odrzucono. Nic nie zmieniono."}</div>`;
        }));
      }
    }
    chat.scrollTop = chat.scrollHeight;
    if (r.done) {
      think.remove();
      const a = r.answer || { kind: "error" };
      turn.insertAdjacentHTML("beforeend", answerCard(a));
      $$("[data-goto]", turn).forEach((b) => (b.onclick = () => { location.hash = "#" + b.dataset.goto; }));
      if (a.saved && a.saved.length) toast(`Asystent zapisał: ${a.saved.join(", ")}`);
      chat.scrollTop = chat.scrollHeight;
      await refresh();
      break;
    }
    await new Promise((res) => setTimeout(res, 450));
  }
  job = null;
  $("#ask-send").disabled = false;
}

// ------------------------------------------------------------ zdarzenia globalne

$("#open-agent").onclick = openAgent;
$("#close-agent").onclick = () => ($("#agent").hidden = true);
$("#ask").onsubmit = (e) => { e.preventDefault(); ask($("#ask-text").value); };
$("#ask-text").onkeydown = (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); ask(e.target.value); } };
$$("#chips button").forEach((c) => (c.onclick = () => ask(c.dataset.q)));
$("#reset").onclick = async () => {
  if (!confirm("Wczytać dane DEMO od nowa? Zapisane zdarzenia, zgłoszenia i wersje planu z tej bazy znikną.")) return;
  try { toast((await api("/api/reset", {})).message); } catch (e) { toast(e.message, true); }
  picked.clear();
  $("#chat").querySelectorAll(".msg-me, .turn").forEach((x) => x.remove());
  $("#dr-intro").hidden = false;
  await refresh();
};
window.addEventListener("hashchange", route);
window.addEventListener("beforeprint", () => { if (S) buildPrint(); });
document.addEventListener("keydown", (e) => {
  if (dlg.open || e.target.closest("input, textarea, select") || e.metaKey || e.ctrlKey || e.altKey) return;
  const flows = { 1: "zone_failure", 2: "vehicle_unavailable", 3: "route_closed", 4: "request" };
  if (flows[e.key]) openFlow(flows[e.key]);
  if (e.key === "Escape") $("#agent").hidden = true;
});

route();
refresh();
checkModel();
setInterval(() => { if (!dlg.open && !job && document.visibilityState === "visible") refresh(); }, 60000);
