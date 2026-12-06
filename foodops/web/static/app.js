/* Offline FoodOps · panel operatora (T41). Bez bibliotek i bez sieci: tylko nasz lokalny serwer. */
"use strict";

const $ = (s, el = document) => el.querySelector(s);
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const key = () => (crypto.randomUUID ? crypto.randomUUID() : String(Date.now()) + Math.random());
let S = null;            // ostatni stan z serwera
let flashChanges = false;

async function api(path, body) {
  const opt = body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json", "X-FoodOps": "1" }, body: JSON.stringify(body),
  };
  let res;
  try {
    res = await fetch(path, opt);
  } catch (e) {
    throw new Error("Panel nie odpowiada. Czy okno z „python -m foodops.web” jest otwarte?");
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok || data.ok === false) throw new Error(data.message || `Błąd ${res.status}`);
  return data;
}

function toast(text, bad = false) {
  const t = $("#toast");
  t.innerHTML = `<svg class="ic"><use href="#i-${bad ? "x" : "check"}"/></svg><span>${esc(text)}</span>`;
  t.classList.toggle("bad", bad);
  t.hidden = false;
  clearTimeout(toast.t);
  toast.t = setTimeout(() => (t.hidden = true), bad ? 7000 : 4200);
}

const nm = (s) => String(s ?? "").replace(/\s*\(DEMO\)/g, "");  // oznaczenie DEMO jest raz, w nagłówku planu
const n = (x) => (x == null ? "?" : Number.isInteger(x) ? String(x) : String(Math.round(x * 100) / 100).replace(".", ","));
const plural = (k, one, few, many) => {
  const a = Math.abs(k), d = a % 10, t = a % 100;
  if (a === 1) return one;
  return d >= 2 && d <= 4 && (t < 12 || t > 14) ? few : many;
};

// ------------------------------------------------------------ odświeżenie

async function refresh() {
  try {
    S = await api("/api/stan");
  } catch (e) {
    $("#plan").innerHTML = `<div class="err">${esc(e.message)}</div>`;
    return;
  }
  renderFacts();
  renderAlarm();
  renderPlan();
  renderSide();
  renderPicks();
  renderDock();
  if (flashChanges) {
    flashChanges = false;
    const c = $(".changes");
    if (c) {
      c.classList.add("flash");
      c.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  }
}

function renderFacts() {
  const old = S.data_age_min >= 60;
  $("#facts").innerHTML = `
    <div><dt>Czas planu</dt><dd>${esc(S.now_hm)}</dd></div>
    <div><dt>Dane z eksportu WMS</dt><dd class="${old ? "old" : ""}">${esc(S.data_as_of)} · ${S.data_age_min} min temu</dd></div>
    <div><dt>Ostatni zapisany plan</dt><dd>${S.saved_version ? `v${S.saved_version} · ${esc(S.saved_at)}` : "jeszcze żaden"}</dd></div>`;
}

function renderAlarm() {
  const box = $("#alarm");
  if (!S.alarms.length) {
    box.innerHTML = `<div class="alarm-row alarm-calm"><svg class="ic"><use href="#i-check"/></svg>
      <span class="alarm-t">Wszystkie strefy i pojazdy działają. Zgłoś zdarzenie przyciskiem poniżej, gdy coś się zmieni.</span></div>`;
    return;
  }
  box.innerHTML = S.alarms.map((a) => `
    <div class="alarm-row alarm-${a.level}">
      ${a.level === "alarm" ? '<span class="pulse" aria-hidden="true"></span>' : '<svg class="ic"><use href="#i-truck"/></svg>'}
      <div><div class="alarm-t">${esc(a.title)}</div><div class="alarm-d">${esc(a.detail)}</div></div>
      ${a.held ? `<div class="alarm-n"><b>${a.held}</b>${plural(a.held, "partia wstrzymana", "partie wstrzymane", "partii wstrzymanych")}</div>` : ""}
    </div>`).join("");
}

function renderPlan() {
  const d = S.draft, c = S.changes;
  const same = S.draft_same_as_saved;
  const title = same ? `Plan v${S.saved_version}` : (S.saved_version ? `Nowy projekt planu` : `Projekt pierwszego planu`);
  const tag = same ? `<span class="tag tag-saved">zapisany ${esc(S.saved_at)}</span>`
    : `<span class="tag tag-draft">niezapisany projekt</span>`;
  const notCovered = d.counts.shortages;
  let html = `
    <div class="plan-head">
      <h2 class="plan-title">${title}</h2>${tag}<span class="tag tag-demo">DEMO</span>
      <div class="plan-meta">na ${esc(d.horizon_h)} h, do ${esc(d.until)} · drogi wg lokalnego wykazu${d.routes_as_of ? ` z ${esc(d.routes_as_of)}` : ""}</div>
    </div>
    <div class="kpis">
      <div class="kpi"><b>${d.counts.trips}</b><span>${plural(d.counts.trips, "kurs", "kursy", "kursów")} do wyjazdu</span></div>
      <div class="kpi"><b>${d.counts.covered}<span class="faint" style="font-size:1.1rem">/${d.counts.requests}</span></b><span>zgłoszeń pokrytych w całości</span></div>
      <div class="kpi ${notCovered ? "bad" : ""}"><b>${notCovered}</b><span>${plural(notCovered, "potrzeba", "potrzeby", "potrzeb")} bez pokrycia</span></div>
      <div class="kpi ${d.counts.holds ? "warn" : ""}"><b>${d.counts.holds}</b><span>${plural(d.counts.holds, "partia wstrzymana", "partie wstrzymane", "partii wstrzymanych")}</span></div>
    </div>`;

  if (d.violations.length) {
    html += `<div class="err"><b>Tego planu nie wolno zapisać:</b> ${d.violations.map(esc).join("; ")}</div>`;
  }

  if (!same && c.from) {
    const worse = c.items.filter((i) => i.kind === "worse").length;
    const fresh = c.items.filter((i) => i.kind === "new").length;
    const better = c.items.filter((i) => i.kind === "better").length;
    const moved = c.items.filter((i) => i.kind === "moved").length;
    const parts = [];
    if (worse) parts.push(`<b style="color:var(--red)">${worse} ${plural(worse, "pozycja dostanie", "pozycje dostaną", "pozycji dostanie")} mniej</b>`);
    if (fresh) parts.push(`<b style="color:var(--navy)">${fresh} ${plural(fresh, "nowe zgłoszenie", "nowe zgłoszenia", "nowych zgłoszeń")}</b>`);
    if (better) parts.push(`<b style="color:var(--green)">${better} ${plural(better, "pozycja dostanie", "pozycje dostaną", "pozycji dostanie")} więcej</b>`);
    if (moved) parts.push(`${moved} ${plural(moved, "zmiana", "zmiany", "zmian")} partii lub kursu`);
    if (c.new_holds) parts.push(`${c.new_holds} ${plural(c.new_holds, "nowe wstrzymanie", "nowe wstrzymania", "nowych wstrzymań")}`);
    const label = { worse: "mniej", new: "nowe", better: "więcej", moved: "zmiana" };
    html += `<div class="block changes-block">
      <div class="block-head"><h3>Co się zmieniło względem v${c.from}</h3></div>
      <p class="summary-line">${parts.join(" · ") || "Bez zmian dla odbiorców."}</p>
      ${c.items.length ? `<div class="changes">${c.items.map((i) => `
        <div class="ch ch-${i.kind}">
          <span class="ch-bar"></span>
          <div>
            <div><span class="ch-label">${label[i.kind]}</span><span class="ch-who">${esc(nm(i.who))}</span> <span class="ch-what">· ${esc(i.what)}</span></div>
            <div class="ch-qty">${i.kind === "new" ? "dostanie " : `<span class="from">${esc(i.before)}</span> <span class="arr">→</span> `}<span class="to">${esc(i.after)}</span>${i.short_after ? ` <span class="short">brakuje ${esc(i.short_after)}</span>` : ""}</div>
            <div class="ch-why">Powód: ${esc(nm(i.reason))}</div>
          </div>
        </div>`).join("")}</div>` : ""}
      <details class="more"><summary>Wszystkie zmiany z silnika planu (${c.engine.length})</summary>
        <ul class="engine-list">${c.engine.map((e) => `<li><span class="mono">${esc(e.what)}</span>: ${esc(e.before || "—")} → ${esc(e.after || "—")} · ${esc(e.reason)}</li>`).join("")}</ul>
      </details>
    </div>`;
  } else if (!S.saved_version) {
    html += `<p class="summary-line muted">To pierwszy plan: nie ma jeszcze wersji do porównania. Sprawdź kursy i zapisz go na dole ekranu.</p>`;
  }

  html += `<div class="block">
    <div class="block-head"><h3>Kursy</h3><span class="muted">kto, czym, kiedy wyjeżdża i co wiezie</span></div>
    ${d.trips.length ? `<div class="trips">${d.trips.map(trip).join("")}</div>` : `<p class="empty">Brak kursów w tym planie.</p>`}
  </div>`;
  $("#plan").innerHTML = html;
}

function meter(label, used, max, unit, digits) {
  const f = (x) => n(Math.round(x * 10 ** digits) / 10 ** digits);
  if (!max) return `<div class="meter"><span>${label}</span><b>${f(used)} ${unit}</b></div>`;
  const pct = Math.min(100, Math.round((used / max) * 100));
  return `<div class="meter ${pct > 85 ? "hi" : ""}"><span>${label}</span><b>${f(used)} <em>/ ${f(max)} ${unit}</em></b><i style="--w:${pct}%"></i></div>`;
}

function trip(t) {
  return `<article class="trip">
    <div class="trip-top">
      <div class="trip-k">${esc(t.label)}</div>
      <div><div class="trip-to">${esc(nm(t.recipient))}${t.priority ? `<span class="prio prio-${t.priority}">P${t.priority}</span>` : ""}</div>
        <div class="trip-when">wyjazd ${esc(t.depart)} · powrót ${esc(t.return)}</div></div>
      <div class="veh"><b>${esc(t.vehicle)}</b>${t.refrigerated ? "z chłodnią" : "bez chłodzenia"}</div>
    </div>
    <div class="meters">${meter("ładunek", t.load_kg, t.capacity_kg, "kg", 0)}${meter("paliwo na kurs", t.fuel_needed_l, t.fuel_l, "l", 1)}</div>
    <ul class="lines">${t.lines.map((l) => `<li><span>${esc(l.product)}</span><span class="q">${esc(l.qty)}</span>
      <span class="where">${esc(l.location)} · partia ${esc(l.lot)}</span></li>`).join("")}</ul>
  </article>`;
}

function renderSide() {
  const d = S.draft;
  const zones = S.zones.map((z) => `
    <div class="zone ${z.failed ? "failed" : ""}">
      <b>${esc(z.id)}</b> <small style="display:inline">${esc(z.type)}</small>
      ${z.cooled ? `<span class="t">${z.temp == null ? "—" : n(z.temp) + " °C"}</span>
        <small>norma ${n(z.min)}…${n(z.max)} °C · ${esc(z.temp_ts || "")} ${z.temp_src === "pomiar ręczny" ? "pomiar ręczny" : "czujnik"}</small>`
        : `<span class="t">—</span><small>bez kontroli temperatury</small>`}
      <span class="st">${z.failed ? `awaria od ${esc(z.since)}` : "działa"}</span>
    </div>`).join("");
  const veh = S.vehicles.map((v) => `
    <div class="veh-tile ${v.off ? "off" : ""}"><b>${esc(v.id)}</b> · ${v.refrigerated ? "chłodnia" : "bez chłodzenia"}<br>
      ${v.off ? "<b>niedostępny</b>" : `${esc(v.from)}–${esc(v.to)}`} · ${n(v.capacity_kg)} kg · ${n(v.fuel_l)} l</div>`).join("");

  const short = d.shortages.map((s) => `
    <li><div class="row"><span><b>${esc(nm(s.who))}</b></span><span class="q" style="color:var(--red)">${esc(s.qty)}</span></div>
      <div class="why">${esc(s.what)} · na ${esc(s.due)} · <b>${esc(s.reason)}</b></div>
      <div class="code" title="${esc(s.code)}">${esc(s.reason_text)}</div></li>`).join("");
  const holds = d.holds.map((h) => `
    <li><div class="row"><span><b>${esc(h.product)}</b></span><span class="q">${esc(h.qty)}</span></div>
      <div class="why">${esc(h.location)} · ${esc(h.lot)}${h.measure ? ` · ostatni pomiar ${esc(h.measure)}` : ""}</div></li>`).join("");
  const unconf = d.unconfirmed.map((u) => `
    <li><b>${esc(nm(u.who) || u.subject)}</b><div class="why">${esc(u.subject)} Do potwierdzenia: ${esc(u.missing)}.</div></li>`).join("");
  const excl = d.exclusions.map((e) => `
    <li><div class="row"><span><b>${esc(e.product)}</b></span><span class="code">${esc(e.lot)}</span></div><div class="why">${esc(e.reason_text)}</div></li>`).join("");

  $("#side").innerHTML = `
    <section class="panel ${d.shortages.length ? "panel-red" : ""}">
      <h3>Czego nie pokryjemy <span class="count">${d.shortages.length}</span></h3>
      ${short ? `<ul class="list">${short}</ul>` : `<p class="empty">Wszystkie zgłoszenia pokryte.</p>`}
    </section>
    <section class="panel ${d.holds.length ? "panel-ochre" : ""}">
      <h3>Wstrzymane do oceny <span class="count">${d.holds.length}</span></h3>
      ${holds ? `<ul class="list">${holds}</ul>${d.hold_sources.map((s) => `<span class="src">wg procedury ${esc(s)}</span>`).join(" ")}
        <p class="faint" style="font-size:.82rem;margin:8px 0 0">O dopuszczeniu partii decyduje człowiek, nie system.</p>`
        : `<p class="empty">Brak wstrzymanych partii.</p>`}
    </section>
    <section class="panel">
      <h3>Stan magazynu</h3>
      <div class="zones">${zones}</div>
      <div class="vehicles">${veh}</div>
    </section>
    ${unconf ? `<section class="panel"><h3>Nie potwierdzono <span class="count">${d.unconfirmed.length}</span></h3><ul class="list">${unconf}</ul></section>` : ""}
    ${excl ? `<section class="panel"><h3>Wyłączone z wydań <span class="count">${d.exclusions.length}</span></h3><ul class="list">${excl}</ul></section>` : ""}`;
}

function renderPicks() {
  const p = S.draft.picks;
  let last = null;
  const rows = p.map((r) => {
    const rack = r.location.split("/")[0];
    const start = rack !== last;
    last = rack;
    return `<tr class="${start ? "rack-start" : ""}"><td class="mono">${esc(r.location)}</td><td>${esc(r.product)}</td>
      <td class="n">${esc(r.qty)}</td><td class="mono">${esc(r.lot)}</td><td>${esc(r.trip)} · ${esc(nm(r.to))}</td></tr>`;
  }).join("");
  const open = $("#picks details")?.open ? "open" : "";
  $("#picks").innerHTML = `<details ${open}>
    <summary>Lista kompletacyjna <span class="muted">${p.length} ${plural(p.length, "pozycja", "pozycje", "pozycji")}, według regałów</span>
      <button class="btn btn-quiet" type="button" id="print"><svg class="ic"><use href="#i-print"/></svg>Drukuj</button></summary>
    <table class="t"><thead><tr><th>Regał</th><th>Produkt</th><th style="text-align:right">Ilość</th><th>Partia</th><th>Kurs i odbiorca</th></tr></thead>
    <tbody>${rows}</tbody></table></details>`;
  $("#print").onclick = (e) => { e.preventDefault(); $("#picks details").open = true; window.print(); };
}

function renderDock() {
  const dock = $("#dock");
  if (S.draft_same_as_saved || S.draft.violations.length) {
    dock.hidden = true;
    return;
  }
  const next = (S.saved_version || 0) + 1;
  const worse = S.changes.items.filter((i) => i.kind === "worse").length;
  const what = S.saved_version
    ? (worse ? `${worse} ${plural(worse, "pozycja dostanie", "pozycje dostaną", "pozycji dostanie")} mniej niż w v${S.saved_version}. Sprawdź powody powyżej.` : `Projekt różni się od v${S.saved_version}.`)
    : "Pierwszy plan po wczytaniu danych.";
  dock.innerHTML = `
    <div class="dock-text"><b>Projekt planu czeka na Twoją decyzję</b><span>${esc(what)} Zapis nie zmienia stanu magazynu.</span></div>
    <div class="btns"><button class="btn btn-green btn-big" id="save-plan" type="button"><svg class="ic"><use href="#i-check"/></svg>Zapisz plan v${next}</button></div>`;
  dock.hidden = false;
  $("#save-plan").onclick = savePlan;
}

async function savePlan() {
  const b = $("#save-plan");
  b.disabled = true;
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
  zone_failure: { title: "Awaria chłodni", ask: "Która strefa przestała chłodzić?" },
  vehicle_unavailable: { title: "Pojazd niedostępny", ask: "Który pojazd nie może jechać?" },
  route_closed: { title: "Droga zamknięta", ask: "Do kogo nie dojedziemy?" },
  request: { title: "Nowe zgłoszenie", ask: "Kto, czego, ile i na kiedy?" },
};
const dlg = $("#flow");

function sheet(kind, step, total, body, foot, ask) {
  dlg.innerHTML = `
    <div class="sheet-head"><div><h2 id="flow-title">${FLOW[kind].title}</h2><p>${ask || FLOW[kind].ask}</p>
      <div class="steps">${Array.from({ length: total }, (_, i) => `<i class="${i < step ? "on" : ""}"></i>`).join("")}</div></div>
      <button class="icon-btn" type="button" data-close aria-label="Zamknij"><svg class="ic"><use href="#i-x"/></svg></button></div>
    <div class="sheet-body">${body}</div>
    <div class="sheet-foot">${foot}</div>`;
  dlg.querySelectorAll("[data-close]").forEach((b) => (b.onclick = () => dlg.close()));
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
      sub: v.off ? "już niedostępny" : `${n(v.capacity_kg)} kg · ${n(v.fuel_l)} l paliwa · ${v.from}–${v.to}`,
    }));
  } else {
    items = S.routes.map((r) => ({
      id: r.id, dis: r.closed, title: nm(r.to_name), big: "",
      sub: r.closed ? "już zamknięta" : `${n(r.km)} km · ${n(r.min)} min · trasa ${r.id}`,
    }));
  }
  const body = `<div class="choices">${items.map((i) => `
    <button class="choice" type="button" data-id="${esc(i.id)}" ${i.dis ? "disabled" : ""}>
      <b>${esc(i.title)}</b>${i.big ? `<span class="big">${esc(i.big)}</span>` : ""}<span>${esc(i.sub)}</span></button>`).join("")}</div>`;
  sheet(kind, 1, 2, body, `<span class="grow">Wybierz jedną pozycję. Nic jeszcze nie zapisujemy.</span>
    <button class="btn btn-quiet" type="button" data-close>Anuluj</button>`);
  dlg.querySelectorAll(".choice").forEach((b) => (b.onclick = () => previewFlow(kind, b.dataset.id)));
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
  const body = `<div class="preview-h ${red ? "red" : ""}">${esc(p.headline)}</div>
    ${p.items.length ? `<ul class="preview-list">${p.items.map((i) => { const [a, ...r] = i.split(" · "); return `<li><b>${esc(nm(a))}</b>${r.length ? ` <span class="muted">· ${esc(r.join(" · "))}</span>` : ""}</li>`; }).join("")}</ul>` : ""}
    ${p.source ? `<span class="src" style="margin-top:12px">wg procedury ${esc(p.source)}</span>` : ""}
    <div id="flow-err"></div>`;
  sheet(kind, 2, 2, body, `<button class="btn btn-quiet" type="button" id="back">Wróć</button>
    <span class="grow">Po zapisie plan przeliczy się sam. Nową wersję zapiszesz osobno.</span>
    <button class="btn ${red ? "btn-red" : "btn-navy"} btn-big" type="button" id="go">${esc(p.action)}</button>`,
    "Sprawdź, co się stanie, i potwierdź.");
  $("#back").onclick = () => openFlow(kind);
  const go = $("#go");
  go.focus();
  go.onclick = async () => {
    go.disabled = true;
    go.textContent = "Zapisuję…";
    try {
      const r = await api("/api/zapis", { kind, target, key: k });
      dlg.close();
      toast(r.duplicate ? r.message : `${r.message} Plan przeliczony: sprawdź zmiany i zapisz nową wersję.`);
      flashChanges = true;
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
  const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}T${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
  const hhmm = (d) => `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
  const dues = [["za 2 h", plus(2)], ["za 4 h", plus(4)], [`dziś ${hhmm(at(18))}`, at(18)], [`dziś ${hhmm(at(20))}`, at(20)]].filter(([, d]) => d > base);

  const body = `
    <div class="field"><span class="lbl">Odbiorca</span>
      <div class="choices" id="f-rec">${S.recipients.map((r) => `<button class="choice" type="button" data-id="${esc(r.id)}">
        <b>${esc(nm(r.name))}</b><span>priorytet ${r.priority}${r.route ? "" : " · brak trasy w wykazie"}${r.route_closed ? " · droga zamknięta" : ""}</span></button>`).join("")}</div></div>
    <div class="field"><span class="lbl">Czego potrzebuje <span class="hint">grupa albo konkretny produkt</span></span>
      <div class="seg" id="f-grp">${groups.map(([id, l]) => `<button type="button" data-id="${id}">${l}</button>`).join("")}</div>
      <select class="sel" id="f-prod" style="margin-top:10px"><option value="">…albo wybierz konkretny produkt</option>
        ${S.products.map((p) => `<option value="${esc(p.id)}" data-unit="${esc(p.unit)}">${esc(p.name)}</option>`).join("")}</select></div>
    <div class="field"><span class="lbl">Ile</span>
      <div class="qty-row"><input class="num" id="f-qty" inputmode="decimal" placeholder="80" aria-label="Ilość">
        <div class="seg" id="f-unit">${units.map((u) => `<button type="button" data-id="${u}" aria-pressed="${u === f.unit}">${u}</button>`).join("")}</div></div></div>
    <div class="field"><span class="lbl">Na kiedy</span>
      <div class="qty-row"><div class="seg" id="f-due">${dues.map(([l, d]) => `<button type="button" data-id="${iso(d)}">${l}</button>`).join("")}</div>
        <input class="time" type="time" id="f-time" aria-label="Inna godzina"></div></div>
    <div class="sentence" id="f-sum"></div><div id="flow-err"></div>`;
  sheet("request", 1, 1, body, `<button class="btn btn-quiet" type="button" data-close>Anuluj</button>
    <span class="grow">Zgłoszenie dostanie priorytet odbiorcy. Plan przeliczy się sam.</span>
    <button class="btn btn-navy btn-big" type="button" id="go" disabled>Zapisz zgłoszenie i przelicz plan</button>`);

  const pick = (box, id) => box.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.id === id)));
  const update = () => {
    const rec = S.recipients.find((r) => r.id === f.recipient);
    const prod = S.products.find((p) => p.id === f.product);
    const what = f.group ? groups.find((g) => g.id === f.group)?.[1] : null;
    const whatTxt = f.group ? { sucha: "żywności suchej", chlodzona: "żywności chłodzonej", mrozona: "żywności mrożonej" }[f.group] : prod?.name;
    const dueTxt = f.due ? f.due.slice(11, 16) : null;
    const ok = rec && (f.group || f.product) && Number(String(f.qty).replace(",", ".")) > 0 && f.unit && f.due;
    const sum = $("#f-sum");
    sum.classList.toggle("ready", !!ok);
    const q = Number(String(f.qty).replace(",", "."));
    const unitTxt = f.unit === "porcje" && f.qty ? plural(q, "porcję", "porcje", Number.isInteger(q) ? "porcji" : "porcji") : f.unit;
    sum.innerHTML = `<b>${esc(rec ? nm(rec.name) : "Kto?")}</b> potrzebuje <b>${esc(f.qty || "ile?")} ${esc(unitTxt)}</b>
      ${esc(whatTxt || what || "czego?")}, termin <b>${esc(dueTxt || "kiedy?")}</b>.`;
    $("#go").disabled = !ok;
  };
  $("#f-rec").querySelectorAll(".choice").forEach((b) => (b.onclick = () => { f.recipient = b.dataset.id; pick($("#f-rec"), f.recipient); update(); }));
  $("#f-grp").querySelectorAll("button").forEach((b) => (b.onclick = () => {
    f.group = b.dataset.id; f.product = null; $("#f-prod").value = ""; pick($("#f-grp"), f.group);
    if (f.unit !== "porcje" && !["kg", "op.", "szt.", "l"].includes(f.unit)) f.unit = "porcje";
    update();
  }));
  $("#f-prod").onchange = (e) => {
    f.product = e.target.value || null; f.group = null; pick($("#f-grp"), "");
    const u = e.target.selectedOptions[0]?.dataset.unit;
    if (u) { f.unit = u; pick($("#f-unit"), u); }
    update();
  };
  $("#f-qty").oninput = (e) => { f.qty = e.target.value.trim(); update(); };
  $("#f-unit").querySelectorAll("button").forEach((b) => (b.onclick = () => { f.unit = b.dataset.id; pick($("#f-unit"), f.unit); update(); }));
  $("#f-due").querySelectorAll("button").forEach((b) => (b.onclick = () => { f.due = b.dataset.id; $("#f-time").value = ""; pick($("#f-due"), f.due); update(); }));
  $("#f-time").oninput = (e) => {
    if (!e.target.value) return;
    const [h, m] = e.target.value.split(":").map(Number);
    let d = at(h, m);
    if (d <= base) d = new Date(d.getTime() + 24 * 3600e3);
    f.due = iso(d); pick($("#f-due"), ""); update();
  };
  update();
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
      toast(r.duplicate ? r.message : `${r.message} Plan przeliczony: sprawdź zmiany i zapisz nową wersję.`);
      flashChanges = true;
      await refresh();
    } catch (e) {
      go.disabled = false;
      go.textContent = "Zapisz zgłoszenie i przelicz plan";
      $("#flow-err").innerHTML = `<div class="err">${esc(e.message)}</div>`;
    }
  };
}

// ------------------------------------------------------------ agent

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
    $("#model-dot").title = m.ok ? `Model ${m.model} gotowy` : "Model lokalny wyłączony";
    $("#model-line").textContent = m.ok ? `Model lokalny ${m.model} · gotowy` : `Model ${m.model} nie odpowiada. Przyciski na ekranie działają bez modelu.`;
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

async function ask(text) {
  if (!text.trim() || job) return;
  $("#chips").hidden = true;
  add(esc(text), "msg-me");
  const steps = add(`<ul class="msg-steps"></ul><div class="thinking"><span class="spin"></span>Agent myśli… (model lokalny, do ok. 30 s)</div>`);
  $("#ask-text").value = "";
  $("#ask-send").disabled = true;
  try {
    job = (await api("/api/agent", { text })).job;
  } catch (e) {
    steps.remove();
    add(esc(e.message), "msg-err");
    $("#ask-send").disabled = false;
    return;
  }
  let since = 0;
  const rows = {};
  const list = steps.querySelector(".msg-steps");
  const think = steps.querySelector(".thinking");
  while (true) {
    let r;
    try {
      r = await api(`/api/agent/${job}?od=${since}`);
    } catch (e) {
      add(esc(e.message), "msg-err");
      break;
    }
    for (const ev of r.events) {
      since = ev.n + 1;
      if (ev.kind === "step") {
        const icon = ev.state === "running" ? '<span class="spin"></span>'
          : ev.state === "done" ? '<svg class="ic ok-i"><use href="#i-check"/></svg>' : '<svg class="ic bad-i"><use href="#i-x"/></svg>';
        const html = `${icon}<span>${esc(ev.title)}</span>${ev.summary ? `<span class="s">${esc(ev.summary)}</span>` : ""}`;
        if (!rows[ev.id]) { rows[ev.id] = document.createElement("li"); list.appendChild(rows[ev.id]); }
        rows[ev.id].innerHTML = html;
      } else if (ev.kind === "approval") {
        const card = document.createElement("div");
        card.className = "approval";
        card.innerHTML = `<b>Agent chce zapisać: ${esc(ev.title)}</b><p>${esc(ev.preview)}</p>
          <div class="row"><button class="btn btn-green" type="button" data-ok="1">Zapisz</button>
          <button class="btn btn-quiet" type="button" data-ok="0">Odrzuć</button></div>`;
        steps.insertBefore(card, think);
        card.querySelectorAll("button").forEach((b) => (b.onclick = async () => {
          card.querySelectorAll("button").forEach((x) => (x.disabled = true));
          try { await api("/api/agent/zgoda", { job, ok: b.dataset.ok === "1" }); } catch (e) { toast(e.message, true); }
          card.querySelector(".row").innerHTML = `<span class="muted">${b.dataset.ok === "1" ? "Zapisano za Twoją zgodą." : "Odrzucono: nic nie zmieniono."}</span>`;
        }));
      }
    }
    chat.scrollTop = chat.scrollHeight;
    if (r.done) {
      think.remove();
      const a = r.answer || {};
      if (a.stop === "llm_error") {
        add(`Model lokalny nie odpowiedział${a.error ? ` (${esc(a.error)})` : ""}. Użyj przycisków na ekranie: działają bez modelu.`, "msg-err");
      } else {
        const lead = a.has_plan && a.intro ? a.intro : (a.has_plan ? "Plan gotowy. Szczegóły na ekranie po lewej." : a.text);
        add(`${esc(lead)}${a.has_plan ? `<details class="more"><summary>Pełny raport agenta (format 4.2)</summary><pre>${esc(a.text)}</pre></details>` : ""}`, "msg-ai");
      }
      if (a.saved && a.saved.length) { flashChanges = true; toast(`Agent zapisał: ${a.saved.join(", ")}`); }
      await refresh();
      break;
    }
    await new Promise((res) => setTimeout(res, 450));
  }
  job = null;
  $("#ask-send").disabled = false;
}

// ------------------------------------------------------------ zdarzenia

document.querySelectorAll("[data-flow]").forEach((b) => (b.onclick = () => openFlow(b.dataset.flow)));
$("#open-agent").onclick = openAgent;
$("#close-agent").onclick = () => ($("#agent").hidden = true);
$("#ask").onsubmit = (e) => { e.preventDefault(); ask($("#ask-text").value); };
$("#ask-text").onkeydown = (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); ask(e.target.value); } };
$("#chips").querySelectorAll(".chip").forEach((c) => (c.onclick = () => ask(c.textContent)));
$("#reset").onclick = async () => {
  if (!confirm("Wczytać dane DEMO od nowa? Zapisane zdarzenia, zgłoszenia i wersje planu z tej bazy znikną.")) return;
  try { toast((await api("/api/reset", {})).message); } catch (e) { toast(e.message, true); }
  await refresh();
};
document.addEventListener("keydown", (e) => {
  if (dlg.open || e.target.closest("input, textarea, select") || e.metaKey || e.ctrlKey || e.altKey) return;
  const flows = { 1: "zone_failure", 2: "vehicle_unavailable", 3: "route_closed", 4: "request" };
  if (flows[e.key]) openFlow(flows[e.key]);
  if (e.key === "Escape") $("#agent").hidden = true;
});

refresh();
checkModel();
