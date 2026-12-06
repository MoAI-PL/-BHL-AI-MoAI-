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
const status = (dot, text) => `<span class="status"><i class="dot ${dot}"></i>${esc(text)}</span>`;
const prio = (p) => (p ? `<span class="prio ${p === 1 ? "p1" : ""}">P${p}</span>` : "");
const tm = (s) => `<span class="t">${esc(s)}</span>`;   // znak rozpoznawczy: godzina jak w dzienniku zmiany

let S = null;                 // ostatni stan z serwera
let view = "sytuacja";
let recZone = null;           // strefa pokazana w rejestratorze (widok Magazyn)
const picked = new Set();     // pozycje ODZNACZONE z kompletacji (domyślnie wszystkie są zaznaczone), zapamiętane w tej przeglądarce dla danej wersji planu
let pickedFor = null;
const pickStore = () => `foodops.odznaczone.${S.draft.draft_id}`;
const isOn = (p) => !picked.has(pickKey(p));
function loadPicked() {
  if (pickedFor === S.draft.draft_id) return;
  pickedFor = S.draft.draft_id;
  picked.clear();
  try { JSON.parse(localStorage.getItem(pickStore()) || "[]").forEach((k) => picked.add(k)); } catch { /* brak pamięci przeglądarki */ }
}
function savePicked() {
  try { localStorage.setItem(pickStore(), JSON.stringify([...picked])); } catch { /* brak pamięci przeglądarki */ }
}

async function api(path, body) {
  const opt = body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json", "X-FoodOps": "1" }, body: JSON.stringify(body),
  };
  let res;
  try {
    res = await fetch(path, opt);
  } catch (e) {
    throw new Error("Panel nie odpowiada. Sprawdź, czy okno z python -m foodops.web jest nadal otwarte");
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
  if (S) loadPicked();
  $$("#nav a").forEach((a) => a.classList.toggle("on", a.dataset.view === view));
  $("#page-title").textContent = VIEWS[view].title;
  renderChrome();
  renderIncident();
  $("#view").innerHTML = VIEWS[view].render();
  bindView();
}

const unsaved = () => !S.draft_same_as_saved && !S.draft.violations.length;
const nextV = () => (S.saved_version || 0) + 1;
const failedZone = () => S.zones.find((z) => z.failed) || S.zones.find((z) => z.too_warm);

function renderChrome() {
  const d = S.draft;
  $("#page-sub").textContent = `${dayName()}, plan do ${d.until}`;
  const old = S.data_age_min >= 60;
  $("#fresh").className = "fresh" + (old ? " old" : "");
  $("#fresh").innerHTML = `Dane z WMS ${tm(S.data_as_of)}, ${S.data_age_min} min temu`;
  $("#tb-action").innerHTML = unsaved() && view !== "sytuacja" && view !== "kompletacja"
    ? `<button class="btn btn-primary" type="button" data-save>${ic("check")}Zatwierdź wersję ${nextV()}</button>`
    : (unsaved() ? "" : S.saved_version ? `<span class="status t2"><i class="dot ok"></i>Wersja ${S.saved_version} planu obowiązuje od ${esc(S.saved_at)}</span>` : "");

  const alarms = S.alarms.filter((a) => a.level === "alarm").length;
  const count = (id, val, cls = "") => { const b = $(id); b.textContent = val || ""; b.className = "count " + cls; };
  count("#b-sytuacja", S.alarms.length, alarms ? "red" : "");
  $("#b-sytuacja").title = S.alarms.length ? `${S.alarms.length} ${plural(S.alarms.length, "aktywne zdarzenie", "aktywne zdarzenia", "aktywnych zdarzeń")}` : "";
  $("#b-kursy").title = "kursy w planie";
  $("#b-kompletacja").title = "pozycje zaznaczone do wydania";
  $("#b-magazyn").title = "partie wstrzymane";
  count("#b-kursy", d.counts.trips);
  count("#b-kompletacja", d.picks.filter(isOn).length);
  count("#b-magazyn", d.holds.length, d.holds.length ? "red" : "");
}

// dane demo mają stały czas scenariusza (FOODOPS_NOW); nie udajemy dzisiejszej daty
function dayName() {
  return `Stan na ${S.now_hm}, scenariusz demo`;
}

const who = (s) => String(s).replace("zgłosił: ", "zgłosił ").replace(" (panel)", "");

function renderIncident() {
  const red = S.alarms.filter((a) => a.level === "alarm");
  const warn = S.alarms.filter((a) => a.level !== "alarm");
  const also = warn.map((a) => `${esc(a.title)}, ${esc(who(a.detail).split(" · ")[0])}`).join("; ");
  if (red.length) {
    $("#incident").innerHTML = red.map((a, i) => {
      const [since, by] = who(a.detail).split(" · ");
      return `<div class="incident" role="alert">${ic("thermo")}
        <div><div class="inc-title">${esc(a.title)}</div><div class="inc-meta">${esc(since)}${by ? `, ${esc(by)}` : ""}</div></div>
        <div class="inc-facts">
          ${i === 0 && also ? `<span class="inc-also">Także: ${also}</span>` : ""}
          ${view !== "magazyn" && a.held ? `<a class="btn btn-on-red" href="#magazyn">${a.held} ${plural(a.held, "partia wstrzymana", "partie wstrzymane", "partii wstrzymanych")} ${ic("arrow")}</a>` : ""}
        </div></div>`;
    }).join("");
  } else {
    $("#incident").innerHTML = warn.length ? `<div class="warns">${warn.map((a) =>
      `<span class="status"><i class="dot amber"></i><b>${esc(a.title)}</b>${tm(who(a.detail).replace(" · ", ", "))}</span>`).join("")}</div>` : "";
  }
}

// nagłówek widoku: jedno zdanie o tym, co tu jest najważniejsze, i najwyżej jeden przycisk
const pageHead = (title, lead, btn = "") => `<header class="page-head"><div><h2>${esc(title)}</h2>${lead ? `<p class="lead">${lead}</p>` : ""}</div>${btn ? `<div class="hero-btns">${btn}</div>` : ""}</header>`;

// ------------------------------------------------------------ widok: Sytuacja

function logger(z) {
  const last = z.series[z.series.length - 1];
  const bad = z.failed || z.too_warm;
  return `<div class="logger" role="img" aria-label="Rejestrator ${esc(z.id)}: ${n(last.v)} °C o ${esc(last.t)}">
    <div class="lg-top"><span>${esc(z.id)}</span><span>${esc(z.type)}</span><i class="lg-led ${bad ? "" : "ok"}"></i></div>
    <div class="lcd ${bad ? "" : "ok"}">
      <div class="lcd-row"><span class="lcd-num"><span class="lcd-ghost" aria-hidden="true">${n(last.v).replace(/[0-9]/g, "8")}</span><span class="lcd-v">${n(last.v)}</span></span><span class="lcd-u">°C</span></div>
      <div class="lcd-meta"><span>${esc(last.t)}, ${last.manual ? "pomiar ręczny" : "czujnik"}</span><span>norma do ${n(z.max)}°</span></div>
    </div>
    <div class="lg-foot"><span>${bad ? `awaria od ${esc(z.since || last.t)}` : "w normie"}</span><span>${z.held ? `${z.held} ${plural(z.held, "partia wstrzymana", "partie wstrzymane", "partii wstrzymanych")}` : `${z.lots} ${plural(z.lots, "partia", "partie", "partii")}`}</span></div>
  </div>`;
}

// kolejność pracy na dyżurze: zgłoś, sprawdź skutki, zatwierdź, wydaj
function flowLine() {
  const open = unsaved(), blocked = S.draft.violations.length > 0;
  const steps = [
    ["Zdarzenie zgłoszone", S.alarms.length || S.saved_version ? "done" : "next"],
    ["Skutki przeliczone", "done"],
    [open ? `Zatwierdź wersję ${nextV()}` : blocked ? "Plan zablokowany" : `Wersja ${S.saved_version} zatwierdzona`, open ? "now" : blocked ? "bad" : "done"],
    ["Wydanie towaru", open || blocked ? "next" : "now"],
  ];
  return `<ol class="flow-line" aria-label="Kolejność na dyżurze">${steps.map(([t, st], i) =>
    `<li class="${st}"><i>${st === "done" ? ic("check") : i + 1}</i>${esc(t)}</li>`).join("")}</ol>`;
}

function hero() {
  const d = S.draft, c = S.changes;
  const show = failedZone() || S.zones.find((z) => z.cooled && z.series.length > 1);
  let title, lead, btns;
  if (d.violations.length) {
    title = "Tego planu nie wolno zapisać";
    lead = d.violations.join("; ");
    btns = `<a class="btn btn-secondary btn-lg" href="#kursy">Sprawdź kursy</a>`;
  } else if (unsaved()) {
    const worse = c.items.filter((i) => i.kind === "worse").length;
    const fresh = c.items.filter((i) => i.kind === "new").length;
    const why = !S.saved_version ? "To pierwszy plan po wczytaniu danych"
      : [worse && `${worse} ${plural(worse, "odbiorca dostanie", "odbiorców dostanie", "odbiorców dostanie")} mniej niż w wersji ${S.saved_version}`,
        fresh && `${fresh} ${plural(fresh, "nowe zgłoszenie", "nowe zgłoszenia", "nowych zgłoszeń")}`,
        c.new_holds && `${c.new_holds} ${plural(c.new_holds, "nowa partia wstrzymana", "nowe partie wstrzymane", "nowych partii wstrzymanych")}`]
        .filter(Boolean).join(", ") || "Zmieniły się dane z magazynu";
    title = `Wersja ${nextV()} planu czeka na zatwierdzenie`;
    lead = `${why}. Każde zgłoszone zdarzenie tworzy nową wersję planu. Przed zatwierdzeniem sprawdź braki w dostawach poniżej`;
    btns = `<button class="btn btn-primary btn-lg" type="button" data-save>${ic("check")}Zatwierdź wersję ${nextV()}</button>
      <a class="btn btn-ghost btn-lg" href="#kursy">Zobacz kursy</a>`;
  } else {
    title = `Wersja ${S.saved_version} planu obowiązuje`;
    lead = `Zatwierdzona o ${S.saved_at}. Każde nowe zdarzenie przelicza plan i tworzy kolejną wersję do zatwierdzenia`;
    btns = `<a class="btn btn-primary btn-lg" href="#kompletacja">${ic("list")}Lista do wydania</a>
      <a class="btn btn-ghost btn-lg" href="#kursy">Zobacz kursy</a>`;
  }
  const sc = S.saved && unsaved() ? S.saved.counts : null;
  const delta = (k, worseIfUp) => {
    if (!sc || sc[k] == null || sc[k] === d.counts[k]) return "";
    const diff = d.counts[k] - sc[k], bad = worseIfUp ? diff > 0 : diff < 0;
    return `<em class="${bad ? "bad" : "good"}">${diff > 0 ? "+" : "−"}${Math.abs(diff)} wzgl. wersji ${S.saved_version}</em>`;
  };
  const fig = (v, label, cls = "", k = null, worse = false, small = "") =>
    `<div class="fig ${cls}"><b>${v}${small ? `<small>${small}</small>` : ""}</b><span>${label}</span>${k ? delta(k, worse) : ""}</div>`;
  return `<section class="hero">
    <div class="hero-main">
      ${flowLine()}
      <h2>${esc(title)}</h2>
      <p class="lead">${esc(lead)}</p>
      <div class="hero-btns">${btns}</div>
      <div class="figs">
        ${fig(d.counts.trips, plural(d.counts.trips, "kurs do wyjazdu", "kursy do wyjazdu", "kursów do wyjazdu"), "", "trips")}
        ${fig(d.counts.covered, "zgłoszeń zrealizowanych w całości", "", "covered", false, ` z ${d.counts.requests}`)}
        ${fig(d.counts.shortages, plural(d.counts.shortages, "potrzeba bez pokrycia", "potrzeby bez pokrycia", "potrzeb bez pokrycia"), d.counts.shortages ? "red" : "", "shortages", true)}
        ${fig(d.counts.holds, plural(d.counts.holds, "partia wstrzymana", "partie wstrzymane", "partii wstrzymanych"), "", "holds", true)}
      </div>
    </div>
    ${show ? `<div class="hero-side">${logger(show)}
      <a class="link-more" href="#magazyn">Historia temperatur ${ic("arrow")}</a></div>` : ""}
  </section>`;
}

function renderSytuacja() {
  return `<div class="stack">
    ${hero()}
    <div class="grid g-main">
      <div class="stack">${losses()}</div>
      <div class="stack">${eventsList()}</div>
    </div>
  </div>`;
}

function eventsList() {
  const ev = [["zone_failure", "thermo", "Awaria chłodni", "strefa nie utrzymuje temperatury", 1], ["vehicle_unavailable", "truck", "Pojazd niedostępny", "awaria albo brak kierowcy", 2],
    ["route_closed", "road", "Droga zamknięta", "brak dojazdu do odbiorcy", 3], ["request", "plus", "Nowe zgłoszenie", "dodatkowe zapotrzebowanie", 4]];
  return `<section class="card"><div class="card-h"><h3>Zgłoś zdarzenie</h3><span class="t3">plan przeliczy się automatycznie</span></div>
    <div class="events">${ev.map(([k, i, t, s, no]) => `<button class="ev" type="button" data-flow="${k}">${ic(i)}<span class="grow"><b>${t}</b><span>${s}</span></span><kbd>${no}</kbd></button>`).join("")}</div></section>`;
}

const KIND = { worse: ["red", "mniej"], new: ["navy", "nowe"], better: ["ok", "więcej"], moved: ["", "zmiana"] };

// jedna lista „kto na tym traci”: najpierw zmiany względem obowiązującego planu, potem stałe braki
function losses() {
  const d = S.draft, c = S.changes;
  const changes = c.from && !S.draft_same_as_saved ? c.items : [];
  const chRows = changes.map((i) => `<tr>
    <td><span class="who">${esc(nm(i.who))}</span>${prio(i.priority)}<span class="sub">${esc(i.what)}</span></td>
    <td>${i.kind === "new" ? "" : `<span class="strike">${esc(i.before)}</span><br>`}${esc(i.after)}${i.short_after ? `<span class="sub red-t">brakuje ${esc(i.short_after)}</span>` : ""}</td>
    <td class="r">${status(...KIND[i.kind])}</td></tr>`).join("");
  // najpilniejsza: najwyższy priorytet, potem najbliższy termin
  const urgent = [...d.shortages].sort((x, y) => (x.priority || 9) - (y.priority || 9) || String(x.due).localeCompare(String(y.due)))[0];
  const groups = new Map();
  for (const s of d.shortages) { if (!groups.has(s.reason)) groups.set(s.reason, []); groups.get(s.reason).push(s); }
  const shRows = [...groups].sort((x, y) => y[1].length - x[1].length).map(([why, list]) =>
    `<tr class="pick-zone"><td colspan="3">${esc(why[0].toUpperCase() + why.slice(1))}<span>${list.length} ${plural(list.length, "pozycja", "pozycje", "pozycji")} · ${esc(String(list[0].reason_text).replace(/\.$/, ""))}</span></td></tr>` +
    list.map((s) => `<tr class="${s === urgent ? "urgent" : ""}">
    <td><span class="who">${esc(nm(s.who))}</span>${prio(s.priority)}<span class="sub">${esc(s.what)}</span></td>
    <td><span class="qty">${esc(s.qty)}</span></td>
    <td class="r ${s === urgent ? "" : "t2"}">${s === urgent ? `<span class="urgent-t">najpilniejsze</span><br>` : ""}do ${esc(s.due)}</td></tr>`).join("")).join("");
  const unRows = (d.unconfirmed.length ? `<tr class="pick-zone"><td colspan="3">Do potwierdzenia<span>${d.unconfirmed.length} ${plural(d.unconfirmed.length, "zgłoszenie", "zgłoszenia", "zgłoszeń")} · brakuje danych</span></td></tr>` : "") + d.unconfirmed.map((u) => `<tr>
    <td><span class="who">${esc(nm(u.who) || u.subject)}</span><span class="sub">${esc(u.subject)}</span></td>
    <td>${status("amber", "do potwierdzenia")}<span class="sub">do uzupełnienia: ${esc(u.missing)}</span></td><td class="r t3">—</td></tr>`).join("");
  const total = d.shortages.length + d.unconfirmed.length;
  return `${changes.length ? `<section class="card"><div class="card-h"><h3>Zmiany po zatwierdzeniu</h3><span class="t3">w porównaniu z wersją ${c.from}</span></div>
      <table class="tbl"><thead><tr><th>Odbiorca</th><th>Dostanie</th><th class="r">Zmiana</th></tr></thead><tbody>${chRows}</tbody></table>
      <details class="engine"><summary>Szczegóły z silnika planu (${c.engine.length})</summary>
        <ul>${c.engine.map((e) => `<li><span class="mono">${esc(e.what)}</span>: ${esc(e.before || "—")} → ${esc(e.after || "—")}, ${esc(e.reason)}</li>`).join("")}</ul></details></section>` : ""}
    <section class="card"><div class="card-h"><h3>Braki w dostawach</h3><span class="t3">${total ? `${total} ${plural(total, "pozycja", "pozycje", "pozycji")}, według przyczyny` : ""}</span></div>
      ${total ? `<table class="tbl"><thead><tr><th>Odbiorca</th><th>Brakuje</th><th class="r">Termin</th></tr></thead><tbody>${shRows}${unRows}</tbody></table>`
        : `<div class="empty">Wszystkie zgłoszenia pokryte w całości</div>`}</section>`;
}

function zoneState(z) {
  if (z.failed) return status("red", `awaria od ${z.since}`);
  if (z.too_warm) return status("red", "za ciepło");
  return status("ok", "działa");
}

// ------------------------------------------------------------ moment: rejestrator temperatury

function recorder(z, big, compact = false) {
  const pts = z.series;
  if (pts.length < 2) return `<div class="empty">Brak pomiarów dla tej strefy</div>`;
  const vals = pts.map((p) => p.v);
  const marks = [z.max, z.min].filter((x) => x != null);
  let lo = Math.min(...vals, ...marks), hi = Math.max(...vals, ...marks);
  const pad = Math.max((hi - lo) * 0.15, 0.5);
  lo -= pad; hi += pad;
  const W = 1000, H = 100;
  const x = (i) => (i / (pts.length - 1)) * W;
  const y = (v) => H - ((v - lo) / (hi - lo)) * H;
  const pY = (v) => (y(v) / H) * 100;
  const bad = z.failed || z.too_warm;
  const col = bad ? "#E5533D" : "#8CC7A0";
  const line = pts.map((p, i) => `${x(i).toFixed(1)},${y(p.v).toFixed(2)}`).join(" ");
  const area = `0,${H} ${line} ${W},${H}`;
  const last = pts[pts.length - 1];
  const dots = pts.map((p, i) => p.manual
    ? `<i style="position:absolute;left:calc(40px + (100% - 40px) * ${i / (pts.length - 1)});top:${pY(p.v)}%;width:8px;height:8px;margin:-4px 0 0 -4px;border-radius:50%;border:1.5px solid ${col};background:#111112"></i>` : "").join("");
  const xi = [0, Math.floor((pts.length - 1) / 2), pts.length - 1];
  return `<div class="rec">
    ${compact ? "" : `<div class="rec-head"><span class="rec-v ${bad ? "red" : ""}">${n(last.v)} °C</span>
      ${tm(`${last.t} · ${last.manual ? "pomiar ręczny" : "czujnik"}`)}
      <span class="t3" style="margin-left:auto">norma ${n(z.min)} do ${n(z.max)} °C</span></div>`}
    <div class="rec-plot ${big ? "big" : ""}" ${compact ? 'style="height:120px"' : ""}>
      <svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="Temperatura ${esc(z.id)} od ${esc(pts[0].t)} do ${esc(last.t)}">
        <defs><linearGradient id="fill-${esc(z.id)}" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="${col}" stop-opacity=".16"/><stop offset="1" stop-color="${col}" stop-opacity="0"/></linearGradient></defs>
        ${[0.25, 0.5, 0.75].map((f) => `<line x1="0" x2="${W}" y1="${H * f}" y2="${H * f}" stroke="rgba(237,237,237,.06)" stroke-width="1" vector-effect="non-scaling-stroke"/>`).join("")}
        ${z.max != null ? `<line x1="0" x2="${W}" y1="${y(z.max)}" y2="${y(z.max)}" stroke="#E5533D" stroke-width="1" stroke-dasharray="4 4" vector-effect="non-scaling-stroke"/>` : ""}
        <polygon points="${area}" fill="url(#fill-${esc(z.id)})"/>
        <polyline points="${line}" fill="none" stroke="${col}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke"/>
      </svg>
      ${dots}
      ${z.max != null ? `<span class="rec-y lim" style="top:${pY(z.max)}%">${n(z.max)}°</span>` : ""}
      ${z.min != null ? `<span class="rec-y" style="top:${pY(z.min)}%">${n(z.min)}°</span>` : ""}
      ${xi.map((i) => `<span class="rec-x" style="left:calc(40px + (100% - 40px) * ${i / (pts.length - 1)})">${esc(pts[i].t)}</span>`).join("")}
    </div>
    <div class="rec-legend"><span><i class="lg-line ${bad ? "" : "ok"}"></i>temperatura</span><span><i class="lg-lim"></i>granica normy</span>
      ${pts.some((p) => p.manual) ? `<span><i class="lg-man"></i>pomiar ręczny</span>` : ""}</div>
  </div>`;
}

// ------------------------------------------------------------ widok: Kursy

function renderKursy() {
  const d = S.draft;
  if (!d.trips.length) return `<section class="card empty">Brak kursów w tym planie</section>`;
  // skala tylko na czas kursów (nie całe 12 h), żeby paski były czytelne
  const H = 3600e3, ms = (iso) => new Date(iso).getTime();
  const nowT = ms(S.now);
  const t0 = Math.min(nowT, ...d.trips.map((t) => ms(t.depart_iso))) - 10 * 60e3;
  const t1 = Math.max(t0 + 4 * H, Math.ceil((Math.max(...d.trips.map((t) => ms(t.return_iso))) + 15 * 60e3) / H) * H);
  const pos = (iso) => Math.max(0, Math.min(100, ((ms(iso) - t0) / (t1 - t0)) * 100));
  const ticks = [], nowP0 = ((nowT - t0) / (t1 - t0)) * 100;
  for (let t = Math.ceil(t0 / H) * H; t <= t1; t += H) {
    ticks.push({ p: ((t - t0) / (t1 - t0)) * 100, l: `${String(new Date(t).getHours()).padStart(2, "0")}:00` });
  }
  const grid = ticks.map((t) => `<i class="tl-grid" style="left:${t.p}%"></i>`).join("");
  const nowP = pos(S.now);
  const lanes = S.vehicles.map((v) => {
    const trips = d.trips.filter((t) => t.vehicle === v.id);
    const bars = v.off ? `<div class="tl-off">Niedostępny</div>` : trips.map((t) => {
      const l = pos(t.depart_iso), w = Math.max(pos(t.return_iso) - l, 8);
      return `<div class="tl-trip ${t.priority === 1 ? "p1" : ""}" style="left:calc(${l}% + 2px);width:calc(${w}% - 4px)" title="${esc(t.label)}, ${esc(nm(t.recipient))}, ${esc(t.depart)}–${esc(t.return)}">
        <b>${esc(nm(t.recipient))}</b><span>${esc(t.label)}, ${esc(t.depart)}–${esc(t.return)}</span></div>`;
    }).join("");
    return `<div class="tl-lane"><div class="tl-veh"><b>${esc(v.id)}</b><span>${v.refrigerated ? "z chłodnią" : "bez chłodzenia"}, ${n(v.capacity_kg)} kg</span></div>
      <div class="tl-track">${grid}${bars}${nowP >= 0 && nowP < 100 ? `<i class="tl-now" style="left:${nowP}%"></i>` : ""}</div></div>`;
  }).join("");
  const first = d.trips[0];
  const off = S.vehicles.filter((v) => v.off).map((v) => v.id);
  const head = pageHead(`${d.trips.length} ${plural(d.trips.length, "kurs", "kursy", "kursów")} do realizacji`,
    `Pierwszy wyjazd o ${esc(first.depart)}: pojazd ${esc(first.vehicle)}, odbiorca ${esc(nm(first.recipient))}.${off.length ? ` ${off.length > 1 ? "Pojazdy" : "Pojazd"} ${esc(off.join(", "))} ${off.length > 1 ? "są niedostępne, kursy zaplanowano bez nich" : "jest niedostępny, kursy zaplanowano bez niego"}.` : ""}`);
  const vehs = S.vehicles.map((v) => {
    const trips = d.trips.filter((t) => t.vehicle === v.id).length;
    return `<tr><td><span class="who">${esc(v.id)}</span><span class="sub">${v.refrigerated ? "z chłodnią" : "bez chłodzenia"}</span></td>
      <td>${v.off ? status("amber", "niedostępny") : status("ok", `${trips} ${plural(trips, "kurs", "kursy", "kursów")}`)}</td>
      <td class="r">${n(v.capacity_kg)} kg</td><td class="r">${n(v.fuel_l)} l <span class="t3">(rezerwa ${n(v.fuel_reserve_l)} l)</span></td><td>${tm(`${v.from}–${v.to}`)}</td></tr>`;
  }).join("");
  const routes = S.routes.map((r) => `<tr><td><span class="who">${esc(nm(r.to_name))}</span><span class="sub mono">${esc(r.id)}</span></td>
    <td>${r.closed ? status("amber", "zamknięta") : status("ok", "przejezdna")}</td><td class="r">${n(r.km)} km</td><td class="r">${n(r.min)} min</td></tr>`).join("");
  return `<div class="stack">${head}
    <section class="card"><div class="card-h"><h3>Harmonogram</h3><span class="t3">trasy z lokalnego wykazu dróg</span>
      <span class="right">${unsaved() ? status("amber", `wersja ${nextV()}, do zatwierdzenia`) : status("ok", `wersja ${S.saved_version}, zatwierdzona`)}</span></div>
      <div class="timeline"><div class="tl-scale">${ticks.filter((t) => Math.abs(t.p - nowP0) > 7 && t.p < 99).map((t) => `<span style="left:${t.p}%">${t.l}</span>`).join("")}${nowP >= 0 && nowP < 100 ? `<b class="tl-now-l" style="left:${nowP}%">teraz ${esc(S.now_hm)}</b>` : ""}</div>${lanes}</div>
    </section>
    <section class="card"><div class="card-h"><h3>Kursy i ładunek</h3><span class="t3">rozwiń kurs, aby zobaczyć ładunek</span></div>
      <div class="trip-list">${d.trips.map((t, i) => tripRow(t, i)).join("")}</div></section>
    <div class="grid g-main" style="grid-template-columns:minmax(0,1.2fr) minmax(0,1fr)">
      <section class="card"><div class="card-h"><h3>Pojazdy</h3><span class="t3">${S.vehicles.filter((v) => !v.off).length} z ${S.vehicles.length} dostępne</span></div>
        <table class="tbl"><thead><tr><th>Pojazd</th><th>Stan</th><th class="r">Ładowność</th><th class="r">Paliwo</th><th>Dostępny</th></tr></thead><tbody>${vehs}</tbody></table></section>
      <section class="card"><div class="card-h"><h3>Trasy</h3><span class="t3">${S.routes.filter((r) => r.closed).length ? `${S.routes.filter((r) => r.closed).length} zamknięte` : "wszystkie przejezdne"}</span></div>
        <table class="tbl"><thead><tr><th>Odbiorca</th><th>Stan</th><th class="r">Dystans</th><th class="r">Czas</th></tr></thead><tbody>${routes}</tbody></table></section>
    </div>
  </div>`;
}

function tripRow(t, i) {
  const fuel = t.fuel_l ? `${n(t.fuel_needed_l)} z ${n(t.fuel_l)} l` : `${n(t.fuel_needed_l)} l`;
  return `<details class="trip" ${i === 0 ? "open" : ""}>
    <summary class="trip-h">${ic("arrow", "ic chev")}
      <div class="trip-title"><span class="k">${esc(t.label)}</span><b>${esc(nm(t.recipient))}</b>${prio(t.priority)}</div>
      <dl class="trip-facts">
        <div><dt>Wyjazd i powrót</dt><dd>${esc(t.depart)}–${esc(t.return)}</dd></div>
        <div><dt>Pojazd</dt><dd>${esc(t.vehicle)}${t.refrigerated ? ", z chłodnią" : ""}</dd></div>
        <div><dt>Ładunek</dt><dd>${n(t.load_kg)} <small>z ${n(t.capacity_kg)} kg</small></dd></div>
        <div><dt>Paliwo na kurs</dt><dd>${fuel}</dd></div>
        <div><dt>Pozycje</dt><dd>${t.lines.length}</dd></div>
      </dl>
    </summary>
    <table class="tbl trip-lines"><thead><tr><th>Produkt</th><th>Miejsce</th><th>Partia</th><th class="r">Ilość</th></tr></thead>
      <tbody>${t.lines.map((l) => `<tr><td>${esc(l.product)}</td><td class="mono">${esc(l.location)}</td><td class="mono">${esc(l.lot)}</td><td class="r q">${esc(l.qty)}</td></tr>`).join("")}</tbody></table>
  </details>`;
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
  const done = d.picks.filter(isOn).length;
  const pct = d.picks.length ? Math.round((done / d.picks.length) * 100) : 0;
  let rows = "";
  for (const [z, list] of groupPicks()) {
    rows += `<tr class="pick-zone"><td colspan="6">Strefa ${esc(z)}<span>${list.length} ${plural(list.length, "pozycja", "pozycje", "pozycji")}</span></td></tr>`;
    rows += list.map((p) => {
      const k = pickKey(p);
      return `<tr class="pick ${picked.has(k) ? "off" : "done"}" data-row="${esc(k)}">
        <td style="width:48px"><button class="box" type="button" data-pick="${esc(k)}" aria-pressed="${!picked.has(k)}" aria-label="${picked.has(k) ? "Zaznacz" : "Odznacz"} ${esc(p.product)}">${ic("check")}</button></td>
        <td class="mono">${esc(p.location)}</td><td class="prod">${esc(p.product)}</td>
        <td class="r">${esc(p.qty)}</td><td class="mono">${esc(p.lot)}</td>
        <td>${esc(p.trip)}, ${esc(nm(p.to))}</td></tr>`;
    }).join("");
  }
  const zonesN = groupPicks().size;
  const head = pageHead(`${d.picks.length} ${plural(d.picks.length, "pozycja", "pozycje", "pozycji")} do wydania`,
    `${zonesN} ${plural(zonesN, "strefa", "strefy", "stref")}, ${d.trips.length} ${plural(d.trips.length, "kurs", "kursy", "kursów")}. Lista jest ułożona według stref, aby skrócić drogę kompletacji.` +
    (unsaved() ? ` <span class="warn-t">To wersja ${nextV()} planu, jeszcze niezatwierdzona. Zatwierdź ją przed wydaniem towaru.</span>` : ""),
    unsaved() ? `<button class="btn btn-primary btn-lg" type="button" data-save>${ic("check")}Zatwierdź wersję ${nextV()}</button>`
      : d.picks.length ? `<button class="btn btn-primary btn-lg" type="button" data-print>${ic("print")}Drukuj listę</button>` : "");
  return `<div class="stack">${head}<section class="card">
    <div class="card-h"><h3>Lista kompletacyjna</h3><span class="t3">${unsaved() ? `wersja ${nextV()}, niezatwierdzona` : `wersja ${S.saved_version}, zatwierdzona`}</span>
      <span class="right"><span class="progress">zaznaczone ${done} z ${d.picks.length}<span class="bar"><i style="width:${pct}%"></i></span></span>
      ${picked.size ? `<button class="btn btn-ghost" type="button" data-unpick>Zaznacz wszystkie</button>` : ""}
      ${unsaved() ? `<button class="btn btn-secondary" type="button" data-print>${ic("print")}Drukuj projekt</button>` : ""}</span></div>
    ${d.picks.length ? `<table class="tbl"><thead><tr><th></th><th>Miejsce</th><th>Produkt</th><th class="r">Ilość</th><th>Partia</th><th>Kurs i odbiorca</th></tr></thead><tbody>${rows}</tbody></table>`
      : `<div class="empty">Nic do wydania w tym planie</div>`}
    ${d.picks.length ? `<div class="foot-note">${ic("check")}Na wydruk trafiają tylko zaznaczone pozycje. Kliknij wiersz, aby go odznaczyć. Wybór zostaje po odświeżeniu strony, w tej przeglądarce i dla tej wersji planu</div>` : ""}
    ${d.holds.length ? `<div class="foot-note"><i class="dot red"></i>${d.holds.length} ${plural(d.holds.length, "partia jest wstrzymana", "partie są wstrzymane", "partii jest wstrzymanych")} i nie trafia na listę. Wydanie wyłącznie po decyzji kierownika zmiany</div>` : ""}
  </section></div>`;
}

function buildPrint() {
  const d = S.draft;
  let rows = "", no = 0;
  for (const [z, all] of groupPicks()) {
    const list = all.filter(isOn);
    if (!list.length) continue;
    rows += `<tr class="z"><td colspan="7">Strefa ${esc(z)}</td></tr>`;
    rows += list.map((p) => `<tr><td><span class="sq"></span></td><td>${++no}</td><td class="m">${esc(p.location)}</td>
      <td>${esc(p.product)}</td><td class="r">${esc(p.qty)}</td><td class="m">${esc(p.lot)}</td><td>${esc(p.trip)}, ${esc(nm(p.to))}</td></tr>`).join("");
  }
  const ver = unsaved() ? `wersja ${nextV()} (niezatwierdzona)` : `wersja ${S.saved_version}`;
  $("#print-doc").innerHTML = `
    <div class="pd-head"><svg viewBox="0 0 24 24"><use href="#logo"/></svg>
      <div><div class="brand">FoodOps · Magazyn Północ (dane demo)</div><h1>Lista kompletacyjna</h1></div>
      <div class="meta">stan na ${esc(S.now_hm)} (scenariusz demo)<br>${esc(ver)}<br>${esc(d.created)}–${esc(d.until)}</div></div>
    <div class="pd-info"><span><b>${no}</b> ${plural(no, "pozycja", "pozycje", "pozycji")}${no < d.picks.length ? ` z ${d.picks.length} w planie (pozostałe odznaczone w panelu)` : ""}</span>
      <span>Kursy: ${d.trips.map((t) => `${esc(t.label)} ${esc(t.vehicle)} ${esc(t.depart)}`).join(", ")}</span>
      <span>Dane z WMS ${esc(S.data_as_of)}</span></div>
    ${d.holds.length ? `<div class="pd-alert"><b>Uwaga:</b> ${d.holds.length} ${plural(d.holds.length, "partia wstrzymana", "partie wstrzymane", "partii wstrzymanych")} (${d.holds.map((h) => esc(h.lot)).join(", ")}). Nie wydawać bez decyzji kierownika${d.hold_sources.length ? `, według ${esc(d.hold_sources.join(", "))}` : ""}.</div>` : ""}
    <table class="pd"><thead><tr><th style="width:18px"></th><th style="width:22px">Nr</th><th>Miejsce</th><th>Produkt</th><th class="r">Ilość</th><th>Partia</th><th>Kurs i odbiorca</th></tr></thead><tbody>${rows}</tbody></table>
    <div class="pd-sign"><div>Skompletował(a), godzina</div><div>Sprawdził(a)</div><div>Wydano kierowcy</div></div>
    <div class="pd-foot">Wydruk z lokalnego panelu FoodOps, bez internetu. Liczby z silnika planu, nie z modelu językowego.</div>`;
}

// ------------------------------------------------------------ widok: Magazyn

function renderMagazyn() {
  const d = S.draft;
  const cooled = S.zones.filter((z) => z.cooled && z.series.length > 1);
  if (!cooled.find((z) => z.id === recZone)) recZone = (failedZone() || cooled[0] || {}).id;
  const rz = cooled.find((z) => z.id === recZone);
  const zones = S.zones.map((z) => `<tr>
    <td><span class="who">${esc(z.id)}</span><span class="sub">${esc(z.type)}</span></td>
    <td>${zoneState(z)}</td>
    <td class="r ${z.failed || z.too_warm ? "red-t" : ""}">${z.cooled && z.temp != null ? `${n(z.temp)} °C` : "—"}</td>
    <td class="r t3">${z.cooled ? `${n(z.min)} do ${n(z.max)} °C` : "bez kontroli"}</td>
    <td>${z.temp_ts ? tm(`${z.temp_ts} · ${z.temp_src === "pomiar ręczny" ? "ręczny" : "czujnik"}`) : ""}</td>
    <td class="r">${z.lots}</td><td class="r ${z.held ? "red-t" : "t3"}">${z.held || "—"}</td></tr>`).join("");
  const holds = d.holds.map((h) => `<tr><td>${esc(h.product)}<span class="sub mono">${esc(h.lot)}</span></td>
    <td class="mono">${esc(h.location)}</td><td class="r">${esc(h.qty)}</td><td class="nowrap">${tm(String(h.measure).replace(/\s*\(.*\)$/, ""))}</td>
    <td>${status("red", h.reason)}</td><td class="nowrap">${h.source ? `<span class="src" title="${esc(h.source)}">${ic("doc")}${esc(String(h.source).replace(/ v[\d.]+/, ""))}</span>` : ""}</td></tr>`).join("");
  const excl = d.exclusions.map((e) => `<tr><td>${esc(e.product)}<span class="sub mono">${esc(e.lot)}</span></td>
    <td>${status("amber", e.reason || e.code)}</td><td class="goods">${esc(e.reason_text)}</td></tr>`).join("");
  const fz = failedZone();
  const head = fz
    ? pageHead(`${fz.id} ${fz.failed ? `nie chłodzi od ${fz.since}` : "jest za ciepła"}`,
      `${d.holds.length} ${plural(d.holds.length, "partia czeka", "partie czekają", "partii czeka")} na ocenę. O dopuszczeniu do wydania decyduje kierownik zmiany zgodnie z procedurą, nie system.`)
    : pageHead("Wszystkie strefy w normie", `${S.zones.length} ${plural(S.zones.length, "strefa", "strefy", "stref")}. Nic nie jest wstrzymane.`);
  return `<div class="stack">${head}
    <section class="card"><div class="card-h"><h3>Partie wstrzymane</h3><span class="t3">do decyzji kierownika zmiany</span></div>
      ${holds ? `<table class="tbl"><thead><tr><th>Partia</th><th>Miejsce</th><th class="r">Ilość</th><th>Ostatni pomiar</th><th>Powód</th><th>Procedura</th></tr></thead><tbody>${holds}</tbody></table>`
        : `<div class="empty">Brak wstrzymanych partii</div>`}</section>
    ${rz ? `<section class="card"><div class="card-h"><h3>Rejestrator temperatury</h3><span class="t3">${esc(rz.type)} ${esc(rz.id)}</span>
      <span class="right"><span class="seg" role="group" aria-label="Strefa">${cooled.map((z) => `<button type="button" data-zone="${esc(z.id)}" aria-pressed="${z.id === rz.id}">${esc(z.id)}</button>`).join("")}</span></span></div>
      ${recorder(rz, true)}</section>` : ""}
    <section class="card"><div class="card-h"><h3>Strefy</h3></div>
      <table class="tbl"><thead><tr><th>Strefa</th><th>Stan</th><th class="r">Temperatura</th><th class="r">Norma</th><th>Ostatni pomiar</th><th class="r">Partie</th><th class="r">Wstrzymane</th></tr></thead><tbody>${zones}</tbody></table></section>
    ${excl ? `<section class="card"><div class="card-h"><h3>Wyłączone z wydań</h3></div>
      <table class="tbl"><thead><tr><th>Partia</th><th>Powód</th><th>Szczegóły</th></tr></thead><tbody>${excl}</tbody></table></section>` : ""}
  </div>`;
}

// ------------------------------------------------------------ akcje w widokach

function bindView() {
  $$("[data-flow]").forEach((b) => (b.onclick = () => openFlow(b.dataset.flow)));
  $$("[data-save]").forEach((b) => (b.onclick = savePlan));
  const toggle = (k) => { picked.has(k) ? picked.delete(k) : picked.add(k); savePicked(); render(); };
  $$("[data-unpick]").forEach((b) => (b.onclick = () => { picked.clear(); savePicked(); render(); }));
  $$("[data-row]").forEach((r) => (r.onclick = () => toggle(r.dataset.row)));
  $$("[data-pick]").forEach((b) => (b.onclick = (e) => { e.stopPropagation(); toggle(b.dataset.pick); }));
  $$("[data-zone]").forEach((b) => (b.onclick = () => { recZone = b.dataset.zone; render(); }));
  $$("[data-print]").forEach((b) => (b.onclick = () => { buildPrint(); window.print(); }));
}

async function savePlan() {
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
  zone_failure: { title: "Awaria chłodni", ask: "Która strefa przestała chłodzić?", ic: "thermo", red: true },
  vehicle_unavailable: { title: "Pojazd niedostępny", ask: "Który pojazd nie może jechać?", ic: "truck" },
  route_closed: { title: "Droga zamknięta", ask: "Do kogo nie dojedziemy?", ic: "road" },
  request: { title: "Nowe zgłoszenie", ask: "Kto, czego, ile i na kiedy?", ic: "plus" },
};
const dlg = $("#flow");

function sheet(kind, step, body, foot, ask) {
  const f = FLOW[kind];
  dlg.innerHTML = `
    <div class="m-head">${ic(f.ic, "ic" + (f.red ? " red" : ""))}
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
      sub: z.failed ? "awaria już zgłoszona" : `${z.type}, ${z.lots} ${plural(z.lots, "partia", "partie", "partii")}`,
    }));
  } else if (kind === "vehicle_unavailable") {
    items = S.vehicles.map((v) => ({
      id: v.id, dis: v.off, title: v.id, big: v.refrigerated ? "z chłodnią" : "bez chłodzenia",
      sub: v.off ? "już niedostępny" : `${n(v.capacity_kg)} kg, ${v.from}–${v.to}`,
    }));
  } else {
    items = S.routes.map((r) => ({
      id: r.id, dis: r.closed, title: nm(r.to_name), big: "",
      sub: r.closed ? "już zamknięta" : `${n(r.km)} km, ${n(r.min)} min, trasa ${r.id}`,
    }));
  }
  const body = `<div class="opts">${items.map((i) => `
    <button class="opt" type="button" data-id="${esc(i.id)}" ${i.dis ? "disabled" : ""}>
      <b>${esc(i.title)}</b>${i.big ? `<span class="big">${esc(i.big)}</span>` : ""}<span>${esc(i.sub)}</span></button>`).join("")}</div>`;
  sheet(kind, "Krok 1 z 2", body, `<span class="grow">Wybierz jedną pozycję. Na tym etapie nic nie jest zapisywane</span>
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
      return `<div><span>${esc(nm(a))}</span><b>${esc(b || "")}</b>${tm(r.join(" · "))}</div>`;
    }).join("")}</div>` : ""}
    ${p.source ? `<div style="margin-top:12px"><span class="src">${ic("doc")}według procedury ${esc(p.source)}</span></div>` : ""}
    <div id="flow-err"></div>`;
  sheet(kind, "Krok 2 z 2", body, `<button class="btn btn-ghost" type="button" id="back">Wróć</button>
    <span class="grow">Plan przeliczy się automatycznie. Nową wersję zatwierdzasz osobno</span>
    <button class="btn ${red ? "btn-danger" : "btn-primary"} btn-lg" type="button" id="go">${esc(p.action)}</button>`,
  "Sprawdź wpływ na plan i potwierdź");
  $("#back").onclick = () => openFlow(kind);
  const go = $("#go");
  go.focus();
  go.onclick = async () => {
    go.disabled = true;
    go.textContent = "Zapisuję";
    try {
      const r = await api("/api/zapis", { kind, target, key: k });
      dlg.close();
      toast(r.duplicate ? r.message : `${r.message} Plan przeliczony. Sprawdź zmiany i zatwierdź nową wersję.`);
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
        <b>${esc(nm(r.name))}</b><span>priorytet ${r.priority}${r.route ? "" : ", brak trasy w wykazie"}${r.route_closed ? ", droga zamknięta" : ""}</span></button>`).join("")}</div></div>
    <div class="field"><span class="lbl">Czego potrzebuje <span class="hint">grupa albo konkretny produkt</span></span>
      <div class="chips" id="f-grp">${groups.map(([id, l]) => `<button type="button" data-id="${id}">${l}</button>`).join("")}</div>
      <select class="inp" id="f-prod" style="margin-top:8px"><option value="">albo wybierz konkretny produkt</option>
        ${S.products.map((p) => `<option value="${esc(p.id)}" data-unit="${esc(p.unit)}">${esc(p.name)}</option>`).join("")}</select></div>
    <div class="field"><span class="lbl">Ile</span>
      <div class="row"><input class="inp" id="f-qty" inputmode="decimal" placeholder="80" aria-label="Ilość">
        <div class="chips" id="f-unit">${units.map((u) => `<button type="button" data-id="${u}" aria-pressed="${u === f.unit}">${u}</button>`).join("")}</div></div></div>
    <div class="field"><span class="lbl">Na kiedy</span>
      <div class="row"><div class="chips" id="f-due">${dues.map(([l, d]) => `<button type="button" data-id="${iso(d)}">${l}</button>`).join("")}</div>
        <input class="inp" type="time" id="f-time" aria-label="Inna godzina"></div></div>
    <div class="summary" id="f-sum"></div><div id="flow-err"></div>`;
  sheet("request", "Jeden krok", body, `<button class="btn btn-ghost" type="button" data-close>Anuluj</button>
    <span class="grow">Zgłoszenie otrzyma priorytet odbiorcy</span>
    <button class="btn btn-primary btn-lg" type="button" id="go" disabled>Zapisz i przelicz plan</button>`);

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
      ${esc(whatTxt || "czego?")}, termin <b>${esc(f.due ? f.due.slice(11, 16) : "kiedy?")}</b>`;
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
    go.textContent = "Zapisuję";
    try {
      const r = await api("/api/zapis", {
        type: "request", recipient: f.recipient, group: f.group, product: f.product,
        qty: String(f.qty).replace(",", "."), unit: f.unit, due: f.due, key: f.key,
      });
      dlg.close();
      toast(r.duplicate ? r.message : `${r.message} Plan przeliczony. Sprawdź zmiany i zatwierdź nową wersję.`);
      location.hash = "#sytuacja";
      await refresh();
    } catch (e) {
      go.disabled = false;
      go.textContent = "Zapisz i przelicz plan";
      $("#flow-err").innerHTML = `<div class="err">${esc(e.message)}</div>`;
    }
  };
}

// ------------------------------------------------------------ asystent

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
    $("#model-dot").className = "dot " + (m.ok ? "ok" : "");
    $("#model-dot").title = m.ok ? `Model ${m.model} działa` : "Model lokalny wyłączony";
    $("#model-line").innerHTML = `<i class="dot ${m.ok ? "ok" : "amber"}"></i>${esc(m.model)}${m.ok ? ", lokalnie" : " wyłączony"}`;
    $("#model-line").title = m.ok ? "Model działa na tym komputerze" : "Model nie odpowiada. Przyciski panelu działają bez modelu";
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
  const raw = a.text ? `<details class="ans-raw"><summary>Pełna odpowiedź agenta</summary><pre>${esc(a.text)}</pre></details>` : "";
  const savedList = (a.saved || []).length ? `<p class="t2">Zapisano: ${a.saved.map(esc).join(", ")}</p>` : "";
  switch (a.kind) {
    case "error":
      return `<div class="answer"><div class="ans-k red">${ic("alert")}Model nie odpowiedział</div>
        <p>Asystent nie dokończył polecenia${a.error ? ` (${esc(a.error)})` : ""}. Przyciski na ekranie działają bez modelu.</p>${savedList}</div>`;
    case "refused":
      return `<div class="answer"><div class="ans-k amber">${ic("alert")}Poza zakresem</div><p>${esc(a.intro || a.text)}</p></div>`;
    case "question":
      return `<div class="answer"><div class="ans-k">${ic("clock")}Potrzebuję jeszcze danych</div><p>${esc(a.intro || a.text)}</p>
        <p class="t3">Odpowiedz poniżej albo użyj przycisku Nowe zgłoszenie</p></div>`;
    case "rejected":
      return `<div class="answer"><div class="ans-k">${ic("x")}Odrzucone, nic nie zmieniono</div>
        <p>Nie zgodziłeś się na: ${a.rejected.map(esc).join(", ")}. Dane i plan zostały bez zmian.</p>${savedList}</div>`;
    case "plan": {
      const p = a.plan;
      return `<div class="answer"><div class="ans-k ok">${ic("check")}Plan przeliczony</div>
        ${a.intro ? `<p>${esc(a.intro)}</p>` : ""}
        <div class="ans-stats"><div><b>${p.trips}</b><span>${plural(p.trips, "kurs", "kursy", "kursów")}</span></div>
          <div><b class="${p.shortages ? "red-t" : ""}">${p.shortages}</b><span>bez pokrycia</span></div>
          <div><b>${p.holds}</b><span>wstrzymanych</span></div></div>
        ${savedList}
        <button class="btn btn-secondary" type="button" data-goto="sytuacja">Zobacz wpływ na odbiorców</button>${raw}</div>`;
    }
    case "procedure":
      return `<div class="answer"><div class="ans-k">${ic("doc")}Procedura, dosłowny cytat</div>
        ${a.procedures.map((p) => `<div class="quote">${esc(p.text)}</div>
          <span class="src">${esc(p.id)} v${esc(p.version)} ${esc(p.section)} · ${esc(p.file)}:${esc(p.line)}</span>`).join("")}${raw}</div>`;
    default:
      return `<div class="answer"><p>${esc(a.intro || a.text)}</p>${savedList}</div>`;
  }
}

async function ask(text) {
  if (!text.trim() || job) return;
  $("#dr-intro").hidden = true;
  add(esc(text), "msg-me");
  const turn = add(`<ul class="steps"></ul><div class="thinking"><span class="spin"></span>Asystent pracuje, model lokalny potrzebuje do 2–3 min</div>`, "turn");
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
      think.innerHTML = `<span class="red-t">${esc(e.message)}</span>`;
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
          $(".row", card).outerHTML = `<div class="res">${ic(ok ? "check" : "x")}${ok ? "Zapisano za Twoją zgodą" : "Odrzucono, nic nie zmieniono"}</div>`;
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
$("#cmd").onsubmit = (e) => {
  e.preventDefault();
  const t = $("#cmd-text").value.trim();
  openAgent();
  if (t) { $("#cmd-text").value = ""; ask(t); }
};
$("#close-agent").onclick = () => ($("#agent").hidden = true);
$("#ask").onsubmit = (e) => { e.preventDefault(); ask($("#ask-text").value); };
$("#ask-text").onkeydown = (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); ask(e.target.value); } };
$$("#chips button").forEach((c) => (c.onclick = () => ask(c.dataset.q)));
$("#reset").onclick = async () => {
  if (!confirm("Wczytać dane demo od nowa? Zapisane zdarzenia, zgłoszenia i wersje planu z tej bazy znikną.")) return;
  try { toast((await api("/api/reset", {})).message); } catch (e) { toast(e.message, true); }
  picked.clear(); savePicked(); pickedFor = null;
  $$("#chat .msg-me, #chat .turn").forEach((x) => x.remove());
  $("#dr-intro").hidden = false;
  await refresh();
};
window.addEventListener("hashchange", route);
window.addEventListener("beforeprint", () => { if (S) buildPrint(); });
document.addEventListener("keydown", (e) => {
  if (dlg.open || e.target.closest?.("input, textarea, select") || e.metaKey || e.ctrlKey || e.altKey) return;
  const flows = { 1: "zone_failure", 2: "vehicle_unavailable", 3: "route_closed", 4: "request" };
  if (flows[e.key]) openFlow(flows[e.key]);
  if (e.key === "Escape") $("#agent").hidden = true;
  if (e.key === "/") { e.preventDefault(); $("#cmd-text").focus(); }
});

route();
refresh();
checkModel();
setInterval(() => { if (!dlg.open && !job && document.visibilityState === "visible") refresh(); }, 60000);
