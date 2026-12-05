#!/usr/bin/env python3
"""Tablica zadań COLDLINE na GitHub Issues (jedno issue = jedno zadanie).

Użycie (z katalogu repo, wymaga zalogowanego `gh`):
  python scripts/tablica.py                 # pokaż tablicę w terminalu
  python scripts/tablica.py biore T11       # zajmij zadanie: przypisanie do Ciebie + etykieta „w toku”
  python scripts/tablica.py przeglad T11    # oznacz „do przeglądu” (PR otwarty)
  python scripts/tablica.py zwolnij T11     # oddaj zadanie (np. przed snem, gdy ktoś ma przejąć)
  python scripts/tablica.py odswiez         # przepisz przypięte issue „📋 Tablica zadań” (robi to też GitHub Action)
  python scripts/tablica.py plik            # wpisz tabelę do docs/ZADANIA.md (robi to też GitHub Action)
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
    r = subprocess.run(["gh", *args], capture_output=True, text=True, input=stdin)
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


def status(issue):
    labels = {l["name"] for l in issue["labels"]}
    if issue["state"] == "CLOSED":
        return "✅ gotowe"
    if "do przeglądu" in labels:
        return "👀 do przeglądu"
    if issue["assignees"] or "w toku" in labels:
        return "🔨 w toku"
    return "⬜ wolne"


def render(issues, with_time=True):
    ts = tasks(issues)
    by_id = {task_id(i): i for i in ts}
    rows, counts = [], {}
    for i in ts:
        st = status(i)
        counts[st] = counts.get(st, 0) + 1
        labels = {l["name"] for l in i["labels"]}
        lane = next((k for k, v in LANES.items() if v in labels), "")
        prio = "★" if "★ krytyczne" in labels else next((p for p in ("P0", "P1", "P2") if p in labels), "")
        who = ", ".join("@" + a["login"] for a in i["assignees"]) or "—"
        waiting = [d for d in deps_of(i["body"]) if d in by_id and by_id[d]["state"] != "CLOSED"]
        wait = ", ".join(waiting) if (waiting and st != "✅ gotowe") else "—"
        name = TASK_RE.sub("", i["title"])
        rows.append(f"| {task_id(i)} | {prio} | {lane} | {name} | {st} | {who} | {wait} | #{i['number']} |")
    now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=1))).strftime("%d.%m %H:%M")
    summary = " · ".join(f"{k}: **{v}**" for k, v in sorted(counts.items()))
    head = f"_Aktualizowane automatycznie przy każdej zmianie issue. Ostatnio: {now} (CET)._" if with_time else \
        "_Ta tabela aktualizuje się sama (GitHub Action) przy każdej zmianie issue. Nie edytuj jej ręcznie._"
    return "\n".join([
        head,
        "",
        summary,
        "",
        "**Biorę zadanie:** `python scripts/tablica.py biore T11` · **PR otwarty:** `python scripts/tablica.py przeglad T11` · "
        "**Oddaję:** `python scripts/tablica.py zwolnij T11` · **Gotowe:** PR z `Closes #<nr>` zamyka issue przy scaleniu.",
        "",
        "„Czeka na” = zależności jeszcze niegotowe. Można zacząć na atrapie zgodnej z kontraktem (MASTER_PROMPT.md, 5.1).",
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
        sys.exit(f"STOP: {tid} jest już zajęte przez @{', @'.join(others)}. Weź inne wolne zadanie.")
    n = str(i["number"])
    gh("issue", "edit", n, "-R", REPO, "--add-assignee", "@me", "--add-label", "w toku")
    # Ochrona przed wyścigiem: jeśli w tej samej chwili zajął je ktoś inny, ustępujemy.
    again = json.loads(gh("issue", "view", n, "-R", REPO, "--json", "assignees"))["assignees"]
    others = [a["login"] for a in again if a["login"] != login]
    if others:
        gh("issue", "edit", n, "-R", REPO, "--remove-assignee", "@me")
        sys.exit(f"STOP: @{', @'.join(others)} zajął(-ęła) {tid} w tej samej chwili. Weź inne zadanie.")
    gh("issue", "comment", n, "-R", REPO, "--body", f"🔨 Biorę – @{login}")
    slug = re.sub(r"[^a-z0-9]+", "-", TASK_RE.sub("", i["title"]).lower()).strip("-")[:30]
    print(f"OK: {tid} (#{n}) jest Twoje. Gałąź: git switch -c {tid.lower()}-{slug}")


def cmd_przeglad(tid):
    i = find(tid)
    gh("issue", "edit", str(i["number"]), "-R", REPO, "--add-label", "do przeglądu", "--remove-label", "w toku")
    print(f"OK: {tid} oznaczone „do przeglądu”.")


def cmd_zwolnij(tid):
    i = find(tid)
    gh("issue", "edit", str(i["number"]), "-R", REPO, "--remove-assignee", "@me", "--remove-label", "w toku")
    print(f"OK: {tid} zwolnione. Dopisz w issue notatkę przekazania: co zrobione, co dalej, gdzie kod.")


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
    """Zadania z MASTER_PROMPT.md (5.3) + krótkie nazwy z docs/ZADANIA.md."""
    short = {}
    for line in (ROOT / "docs" / "ZADANIA.md").read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\| ★?(T\d{2}) \| [^|]+ \| ([^|]+) \|", line)
        if m:
            short[m.group(1)] = m.group(2).strip()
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
            desc, dep, time, done, prio = cells[2], "★ i P0 zamknięte", "—", "—", cells[3]
        out.append(dict(id=tid, lane=lane, prio=prio, desc=desc, dep=dep, time=time, done=done,
                        name=short.get(tid, re.sub(r"\*\*", "", desc)[:60])))
    return out


def cmd_utworz():
    for name, color in LABELS.items():
        gh("label", "create", name, "-R", REPO, "--color", color, "--force")
    existing = {task_id(i) for i in tasks(all_issues())}
    for t in parse_prompt():
        if t["id"] in existing:
            continue
        labels = [LANES[t["lane"]], "★ krytyczne" if t["prio"] == "★" else t["prio"]]
        body = (f"**Pas:** {t['lane']} · **Priorytet:** {t['prio']} · **Czas:** {t['time']}\n"
                f"**Zależy od:** {t['dep']}\n\n### Zadanie\n{t['desc']}\n\n### Kryterium gotowości\n{t['done']}\n\n"
                f"---\nSzczegóły: `MASTER_PROMPT.md`, sekcja 5.3. Biorę: `python scripts/tablica.py biore {t['id']}` · "
                f"PR: `Closes #<nr tego issue>`.")
        args = ["issue", "create", "-R", REPO, "--title", f"{t['id']} · {t['name']}", "--body-file", "-"]
        for l in labels:
            args += ["--label", l]
        print(gh(*args, stdin=body).strip())
    cmd_odswiez()


if __name__ == "__main__":
    a = sys.argv[1:]
    cmds = {"biore": cmd_biore, "przeglad": cmd_przeglad, "zwolnij": cmd_zwolnij}
    if not a:
        print(render(all_issues()))
    elif a[0] in cmds and len(a) == 2:
        cmds[a[0]](a[1])
    elif a[0] == "odswiez":
        cmd_odswiez()
    elif a[0] == "plik":
        cmd_plik()
    elif a[0] == "utworz":
        cmd_utworz()
    else:
        sys.exit(__doc__)
