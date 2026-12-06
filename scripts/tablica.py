#!/usr/bin/env python3
"""Tablica zadań Offline FoodOps na GitHub Issues (jedno issue = jedno zadanie).

Użycie (z katalogu repo, wymaga zalogowanego `gh`):
  python scripts/tablica.py                 # pokaż tablicę w terminalu
  python scripts/tablica.py biore T10       # zajmij zadanie: przypisanie do Ciebie + etykieta „w toku”
  python scripts/tablica.py przeglad T10    # oznacz „do przeglądu” (PR otwarty)
  python scripts/tablica.py zwolnij T10     # oddaj zadanie (np. przed snem, gdy ktoś ma przejąć)
  python scripts/tablica.py wolne [🛠️]      # TYLKO zadania do wzięcia (🟢); pusto = trzeba czekać
  python scripts/tablica.py synchronizuj    # po zmianie MASTER_PROMPT.md: opisy wolnych zadań + „Zależy od” wszystkich
  python scripts/tablica.py przebuduj       # przepisuje tytuły, opisy i etykiety WSZYSTKICH zadań według MASTER_PROMPT.md
  python scripts/tablica.py odswiez         # przepisz przypięte issue „📋 Tablica zadań” (robi to też GitHub Action)
  python scripts/tablica.py plik            # wpisz tabelę do docs/ZADANIA.md (robi to też GitHub Action, pod nazwiskiem osoby)
  python scripts/tablica.py utworz          # jednorazowo: etykiety + issues z MASTER_PROMPT.md i docs/ZADANIA.md

Zadanie jest „gotowe”, gdy jego issue jest zamknięte (PR z „Closes #<nr>” zamyka je przy scaleniu).
"""
import datetime
import json
import os
import re
import subprocess
import sys
from pathlib import Path

REPO = os.environ.get("GITHUB_REPOSITORY", "MoAI-PL/-BHL-AI-MoAI-")
ROOT = Path(__file__).resolve().parent.parent
BOARD_TITLE = "📋 Tablica zadań"
TASK_RE = re.compile(r"^(T\d{2}) · ")
LANES = {"🧭": "🧭 rdzeń", "🛠️": "🛠️ acp-ui", "🧠": "🧠 silnik", "🔍": "🔍 dane"}
LABELS = {
    "🧭 rdzeń": "1d76db", "🛠️ acp-ui": "5319e7", "🧠 silnik": "0e8a16", "🔍 dane": "fbca04",
    "★ krytyczne": "b60205", "P0": "d93f0b", "P1": "c5def5", "P2": "ededed",
    "w toku": "f9d0c4", "do przeglądu": "bfdadc", "tablica": "000000",
}


def gh(*args, stdin=None):
    r = subprocess.run(["gh", *args], capture_output=True, text=True, encoding="utf-8", input=stdin)
    if r.returncode:
        sys.exit(f"Błąd gh {' '.join(args[:2])}: {r.stderr.strip()}")
    return r.stdout


def all_issues():
    out = gh("issue", "list", "-R", REPO, "--state", "all", "--limit", "300",
             "--json", "number,title,state,assignees,labels,body")
    return json.loads(out)


def tasks(issues):
    return sorted((i for i in issues if TASK_RE.match(i["title"])), key=lambda i: i["title"])


def task_id(issue):
    return TASK_RE.match(issue["title"]).group(1)


def deps_of(body):
    m = re.search(r"^\*\*Zależy od:\*\* (.*)$", body or "", re.M)
    if not m:
        return []
    text, out = m.group(1), []
    for a, b in re.findall(r"T(\d{2})[–-]T(\d{2})", text):
        out += [f"T{n:02d}" for n in range(int(a), int(b) + 1)]
    out += re.findall(r"T\d{2}", re.sub(r"T\d{2}[–-]T\d{2}", "", text))
    return sorted(set(out))


def prio_of(issue):
    labels = {l["name"] for l in issue["labels"]}
    return "★" if "★ krytyczne" in labels else next((p for p in ("P0", "P1", "P2") if p in labels), "P0")


# Zadania ★/P0, które NIE blokują dodatków P1/P2: materiały robione na sam koniec (demo, prezentacja, pitch)
# i dodatki „mapowanie magazynu”. Dodatki czekają tylko na rdzeń (decyzja kapitanki, nd. 6.12 00:15).
NIE_BLOKUJA_DODATKOW = {"T28", "T29", "T30", "T38", "T39", "T40", "T41"}


def blockers(issue, ts):
    """Co blokuje zadanie: niegotowe zależności + bramka: P1 i P2 dopiero po rdzeniu (★ i P0 poza NIE_BLOKUJA_DODATKOW)."""
    by_id = {task_id(i): i for i in ts}
    out = [d for d in deps_of(issue["body"]) if d in by_id and by_id[d]["state"] != "CLOSED"]
    if prio_of(issue) in ("P1", "P2"):
        open_gate = [task_id(i) for i in ts if prio_of(i) in ("★", "P0") and i["state"] != "CLOSED"
                     and task_id(i) not in NIE_BLOKUJA_DODATKOW]
        if open_gate:
            out.append(f"rdzeń ★/P0 ({len(open_gate)} otwarte)")
    return out


def status(issue, ts=None):
    labels = {l["name"] for l in issue["labels"]}
    if issue["state"] == "CLOSED":
        return "✅ gotowe"
    if "do przeglądu" in labels:
        return "👀 do przeglądu"
    if issue["assignees"] or "w toku" in labels:
        return "🔨 w toku"
    if ts is not None and blockers(issue, ts):
        return "⏳ czeka"
    return "🟢 do wzięcia"


def render(issues, with_time=True):
    ts = tasks(issues)
    by_id = {task_id(i): i for i in ts}
    rows, counts = [], {}
    for i in ts:
        st = status(i, ts)
        counts[st] = counts.get(st, 0) + 1
        labels = {l["name"] for l in i["labels"]}
        lane = next((k for k, v in LANES.items() if v in labels), "")
        prio = prio_of(i)
        who = ", ".join("@" + a["login"] for a in i["assignees"]) or "—"
        waiting = blockers(i, ts) if st in ("⏳ czeka",) else []
        wait = ", ".join(waiting) or "—"
        name = TASK_RE.sub("", i["title"])
        rows.append(f"| {task_id(i)} | {prio} | {lane} | {name} | {st} | {who} | {wait} | #{i['number']} |")
    now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=1))).strftime("%d.%m %H:%M")
    summary = " · ".join(f"{k}: **{v}**" for k, v in sorted(counts.items()))
    head = f"_Aktualizowane automatycznie przy każdej zmianie issue. Ostatnio: {now} (CET)._" if with_time else \
        "_Ta tabela aktualizuje się sama (GitHub Action) przy każdej zmianie issue; commit podpisuje osoba, która zmieniła status. Nie edytuj jej ręcznie._"
    return "\n".join([
        head,
        "",
        summary,
        "",
        "**Biorę zadanie:** `python3 scripts/tablica.py biore T10` · **Oddaję:** `python3 scripts/tablica.py zwolnij T10` · "
        "**Gotowe:** scalony PR z `Closes #<nr>` zamyka issue.",
        "",
        "**Do wzięcia są tylko zadania 🟢.** ⏳ = czeka na zadania z kolumny „Czeka na” (muszą być ✅), nie zaczynamy go. "
        "Lista wolnych: `python3 scripts/tablica.py wolne`.",
        "",
        "| ID | Prio | Pas | Zadanie | Status | Kto | Czeka na | Issue |",
        "|---|---|---|---|---|---|---|---|",
        *rows,
    ])


def find(tid):
    tid = tid.upper()
    for i in tasks(all_issues()):
        if task_id(i) == tid:
            return i
    sys.exit(f"Nie ma issue dla {tid}.")


def me():
    return gh("api", "user", "--jq", ".login").strip()


def cmd_biore(tid):
    i, login = find(tid), me()
    if i["state"] == "CLOSED":
        sys.exit(f"{tid} jest już gotowe (issue zamknięte).")
    others = [a["login"] for a in i["assignees"] if a["login"] != login]
    if others:
        sys.exit(f"STOP: {tid} jest już zajęte przez @{', @'.join(others)}. Wolne zadania: python3 scripts/tablica.py wolne")
    ts = tasks(all_issues())
    blk = blockers(i, ts)
    if blk:
        sys.exit(f"STOP: {tid} jeszcze czeka na: {', '.join(blk)}. Tego zadania nie zaczynamy, dopóki zależności nie są ✅.\n"
                 f"Wolne zadania: python3 scripts/tablica.py wolne")
    n = str(i["number"])
    gh("issue", "edit", n, "-R", REPO, "--add-assignee", "@me", "--add-label", "w toku")
    # Ochrona przed wyścigiem: jeśli w tej samej chwili zajął je ktoś inny, ustępujemy.
    again = json.loads(gh("issue", "view", n, "-R", REPO, "--json", "assignees"))["assignees"]
    others = [a["login"] for a in again if a["login"] != login]
    if others:
        gh("issue", "edit", n, "-R", REPO, "--remove-assignee", "@me")
        sys.exit(f"STOP: @{', @'.join(others)} zajął(-ęła) {tid} w tej samej chwili. Weź inne zadanie.")
    gh("issue", "comment", n, "-R", REPO, "--body", f"🔨 Biorę – @{login}")
    name = TASK_RE.sub("", i["title"]).lower().translate(str.maketrans("ąćęłńóśźż", "acelnoszz"))
    slug = re.sub(r"[^a-z0-9]+", "-", name).strip("-")[:30].strip("-")
    print(f"OK: {tid} (#{n}) jest Twoje. Gałąź: git switch -c {tid.lower()}-{slug}")


def cmd_przeglad(tid):
    i = find(tid)
    gh("issue", "edit", str(i["number"]), "-R", REPO, "--add-label", "do przeglądu", "--remove-label", "w toku")
    print(f"OK: {tid} oznaczone „do przeglądu”.")


def cmd_zwolnij(tid):
    i = find(tid)
    gh("issue", "edit", str(i["number"]), "-R", REPO, "--remove-assignee", "@me", "--remove-label", "w toku")
    print(f"OK: {tid} zwolnione. Dopisz w issue notatkę przekazania: co zrobione, co dalej, gdzie kod.")


ORDER = {"★": 0, "P0": 1, "P1": 2, "P2": 3}

# Podział z MASTER_PROMPT.md 5.6 (decyzja kapitanki):
KAMIL = "kamil2143"
DLA_KAMILA = {"T05", "T06", "T26"}                 # dane: proponujemy WYŁĄCZNIE Kamilowi
NAJPIERW_KAMIL = {"T03", "T19", "T21", "T24", "T28"}  # model/Ollama i laptop demo: najpierw Kamil;
# inni dostają je dopiero wtedy, gdy Kamil ma już zadanie w toku (nie zrobi wszystkiego sam).
DLA_KAMILA |= {"T39"}                                # dodatek „mapowanie magazynu”: dane
DLA_OSOBY = {"T38": "tatarinio", "T40": "NadiaKlimek", "T41": "NadiaKlimek"}  # dodatki „mapowanie magazynu”: proponujemy tylko tej osobie


def cmd_wolne(lane=None):
    """Tylko zadania 🟢 (wolne i z gotowymi zależnościami), w kolejności brania. Pusta lista = trzeba czekać."""
    ts = tasks(all_issues())
    aliases = {"rdzen": "🧭", "rdzeń": "🧭", "agent": "🧭", "acp": "🛠️", "interfejs": "🛠️", "ui": "🛠️",
               "silnik": "🧠", "dane": "🔍", "testy": "🔍", "materialy": "🔍", "materiały": "🔍"}
    mine = aliases.get((lane or "").lower(), lane) if lane else None
    def lane_of(i):
        return next((k for k, v in LANES.items() if v in {l["name"] for l in i["labels"]}), "")
    ready = [i for i in ts if status(i, ts) == "🟢 do wzięcia"]
    login = me()
    is_kamil = login == KAMIL
    kamil_busy = any(t["state"] == "OPEN" and any(a["login"] == KAMIL for a in t["assignees"]) for t in ts)
    reserved = []
    named = [i for i in ready if DLA_OSOBY.get(task_id(i), login) != login]
    ready = [i for i in ready if i not in named]
    if not is_kamil:
        keep = []
        for i in ready:
            tid = task_id(i)
            if tid in DLA_KAMILA or (tid in NAJPIERW_KAMIL and not kamil_busy):
                reserved.append(i)
            else:
                keep.append(i)
        ready = keep
    def unblocks(i):  # ile otwartych zadań bezpośrednio na nie czeka
        return sum(1 for t in ts if t["state"] == "OPEN" and task_id(i) in deps_of(t["body"]))
    ready.sort(key=lambda i: (0 if is_kamil and task_id(i) in DLA_KAMILA | NAJPIERW_KAMIL else 1,
                              ORDER[prio_of(i)], 0 if mine and lane_of(i) == mine else 1, -unblocks(i), task_id(i)))
    if ready:
        print("Zadania 🟢 do wzięcia (od najważniejszego: ★ → P0, przy równym priorytecie najpierw wybrany pas,"
              " potem to, co odblokowuje najwięcej):")
        for i in ready:
            tag = ""
            if task_id(i) in DLA_KAMILA:
                tag = "  ← dane: zadanie dla Ciebie" if is_kamil else ""
            elif task_id(i) in NAJPIERW_KAMIL:
                tag = "  ← model/Ollama: najpierw Ty" if is_kamil else "  (Kamil ma już zadanie, możesz wziąć)"
            print(f"  {task_id(i)}  {prio_of(i):2} {lane_of(i)}  {TASK_RE.sub('', i['title'])}  (#{i['number']}){tag}")
        if reserved:
            print("\nDla Kamila (nie proponujemy innym): " + ", ".join(task_id(i) for i in reserved))
        if named:
            print("\nDla innych osób: " + ", ".join(f"{task_id(i)} (@{DLA_OSOBY[task_id(i)]})" for i in named))
        print("\nZajęcie: python3 scripts/tablica.py biore TNN")
        return
    if reserved:
        print("Wolne są tylko zadania dla Kamila: " + ", ".join(task_id(i) for i in reserved) + ". Dla Ciebie nic teraz.")
    print("Teraz NIE MA zadania do wzięcia. Trzeba zaczekać.")
    waiting = [i for i in ts if status(i, ts) == "⏳ czeka"]
    def who(d):
        x = next((t for t in ts if task_id(t) == d), None)
        if not x:
            return d
        w = ", ".join("@" + a["login"] for a in x["assignees"])
        return f"{d} ({'🔨 ' + w if w else status(x, ts)})"
    waiting.sort(key=lambda i: (len(blockers(i, ts)), ORDER[prio_of(i)]))
    for i in waiting[:5]:
        print(f"  {task_id(i)} {TASK_RE.sub('', i['title'])} – czeka na: {', '.join(who(d) if d.startswith('T') else d for d in blockers(i, ts))}")


def cmd_odswiez():
    issues = all_issues()
    body = render(issues)
    board = next((i for i in issues if i["title"] == BOARD_TITLE and i["state"] == "OPEN"), None)
    if board is None:
        url = gh("issue", "create", "-R", REPO, "--title", BOARD_TITLE, "--label", "tablica", "--body-file", "-", stdin=body).strip()
        gh("issue", "pin", url.rsplit("/", 1)[-1], "-R", REPO)
        print(f"Utworzono i przypięto tablicę: {url}")
    else:
        gh("issue", "edit", str(board["number"]), "-R", REPO, "--body-file", "-", stdin=body)
        print(f"Zaktualizowano tablicę #{board['number']}.")


START, END = "<!-- TABLICA:START -->", "<!-- TABLICA:END -->"


def cmd_plik():
    """Wpisuje aktualną tabelę (status, kto) do docs/ZADANIA.md między znacznikami."""
    path = ROOT / "docs" / "ZADANIA.md"
    text = path.read_text(encoding="utf-8")
    table = f"{START}\n{render(all_issues(), with_time=False)}\n{END}"
    if START in text and END in text:
        text = text[:text.index(START)] + table + text[text.index(END) + len(END):]
    else:
        text = table + "\n\n" + text
    path.write_text(text, encoding="utf-8")
    print("Zaktualizowano docs/ZADANIA.md.")


def parse_prompt():
    """Zadania z MASTER_PROMPT.md (5.3). Nazwa zadania = pogrubiony początek opisu („**Nazwa.**”)."""
    out = []
    for line in (ROOT / "MASTER_PROMPT.md").read_text(encoding="utf-8").splitlines():
        if not re.match(r"^\| ★?T\d{2} \|", line):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split(" | ")]
        tid = cells[0].lstrip("★")
        star = cells[0].startswith("★")
        lane = cells[1]
        if len(cells) == 6:
            desc, dep, time, done, prio = cells[2], cells[3], cells[4], cells[5], ("★" if star else "P0")
        else:
            desc, dep, time, done, prio = cells[2], "rdzeń ★/P0 zamknięty (bez T28–T30, T38–T41)", "—", "—", cells[3]
        out.append(dict(id=tid, lane=lane, prio=prio, desc=desc, dep=dep, time=time, done=done,
                        name=short_name(desc)))
    return out


def short_name(desc):
    m = re.match(r"\*\*(.+?)\*\*", desc)
    name = (m.group(1) if m else re.sub(r"\*\*", "", desc)[:60]).strip()
    return name.rstrip(".:").strip()


def prio_label(prio):
    return "★ krytyczne" if prio == "★" else prio


def cmd_przebuduj():
    """Zmiana koncepcji: każde zadanie z MASTER_PROMPT.md dostaje nowy tytuł, opis i etykiety pasa i priorytetu.
    Przypisania i stan (otwarte / zamknięte) zostają. Zadania, których nie ma w prompcie, trafiają do archiwum."""
    spec = {t["id"]: t for t in parse_prompt()}
    managed = set(LANES.values()) | {"★ krytyczne", "P0", "P1", "P2"}
    for i in tasks(all_issues()):
        tid, n = task_id(i), str(i["number"])
        have = {l["name"] for l in i["labels"]}
        if tid not in spec:
            if not i["title"].startswith(f"{tid} · Archiwum"):
                title = f"{tid} · Archiwum: {TASK_RE.sub('', i['title'])}"
                body = ("> **Archiwum:** zadanie spoza aktualnego planu (nie ma go w MASTER_PROMPT.md).\n\n"
                        + (i["body"] or ""))
                gh("issue", "edit", n, "-R", REPO, "--title", title, "--body-file", "-", stdin=body)
                print(f"{tid}: przeniesione do archiwum")
            continue
        t = spec[tid]
        want = {LANES[t["lane"]], prio_label(t["prio"])}
        args = ["issue", "edit", n, "-R", REPO, "--title", f"{tid} · {t['name']}", "--body-file", "-"]
        for l in sorted(want - have):
            args += ["--add-label", l]
        for l in sorted((have & managed) - want):
            args += ["--remove-label", l]
        gh(*args, stdin=make_body(t))
        print(f"{tid}: {t['name']}")
    cmd_odswiez()


def make_body(t):
    return (f"**Pas:** {t['lane']} · **Priorytet:** {t['prio']} · **Czas:** {t['time']}\n"
            f"**Zależy od:** {t['dep']}\n\n### Zadanie\n{t['desc']}\n\n### Kryterium gotowości\n{t['done']}\n\n"
            f"---\nSzczegóły: `MASTER_PROMPT.md`, sekcja 5.3. Biorę: `python scripts/tablica.py biore {t['id']}` · "
            f"PR: `Closes #<nr tego issue>`.")


def cmd_synchronizuj():
    """Po zmianie MASTER_PROMPT.md: zadania wolne (otwarte, bez przypisania) dostają nowy tytuł i opis,
    a zadania w toku i gotowe tylko nową linię „Zależy od” (ich treści nie ruszamy)."""
    spec = {t["id"]: t for t in parse_prompt()}
    for i in tasks(all_issues()):
        tid = task_id(i)
        if tid not in spec:
            continue
        t = spec[tid]
        if i["state"] == "OPEN" and not i["assignees"]:
            new, title = make_body(t), f"{tid} · {t['name']}"
        else:
            new = re.sub(r"^\*\*Zależy od:\*\* .*$", f"**Zależy od:** {t['dep']}", i["body"], count=1, flags=re.M)
            title = i["title"]
        if new != i["body"] or title != i["title"]:
            gh("issue", "edit", str(i["number"]), "-R", REPO, "--title", title, "--body-file", "-", stdin=new)
            print(f"{tid}: zaktualizowane (Zależy od: {t['dep']})")


def cmd_utworz():
    for name, color in LABELS.items():
        gh("label", "create", name, "-R", REPO, "--color", color, "--force")
    existing = {task_id(i) for i in tasks(all_issues())}
    for t in parse_prompt():
        if t["id"] in existing:
            continue
        labels = [LANES[t["lane"]], "★ krytyczne" if t["prio"] == "★" else t["prio"]]
        body = make_body(t)
        args = ["issue", "create", "-R", REPO, "--title", f"{t['id']} · {t['name']}", "--body-file", "-"]
        for l in labels:
            args += ["--label", l]
        print(gh(*args, stdin=body).strip())
    cmd_odswiez()


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    a = sys.argv[1:]
    cmds = {"biore": cmd_biore, "przeglad": cmd_przeglad, "zwolnij": cmd_zwolnij}
    if not a:
        print(render(all_issues()))
    elif a[0] in cmds and len(a) == 2:
        cmds[a[0]](a[1])
    elif a[0] == "wolne":
        cmd_wolne(a[1] if len(a) > 1 else None)
    elif a[0] == "synchronizuj":
        cmd_synchronizuj()
    elif a[0] == "przebuduj":
        cmd_przebuduj()
    elif a[0] == "odswiez":
        cmd_odswiez()
    elif a[0] == "plik":
        cmd_plik()
    elif a[0] == "utworz":
        cmd_utworz()
    else:
        sys.exit(__doc__)
