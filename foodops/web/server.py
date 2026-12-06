"""Panel operatora Offline FoodOps (T41): lokalny serwer HTTP, tylko biblioteka standardowa.

Słucha wyłącznie na 127.0.0.1, nie pobiera niczego z internetu. Przyciski wołają `engine/api.py` bez modelu
(tak jak CLI), a panel „Zapytaj agenta” uruchamia tę samą pętlę co Air (`agent/loop.py`) ze zgodą przed zapisem.
"""
from __future__ import annotations

import json
import logging
import mimetypes
import threading
import urllib.request
import uuid
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Optional

from foodops.agent.render import RenderContext
from foodops.db.connection import ROOT, database_path, setting
from foodops.domain import models as m
from foodops.engine import api
from foodops.web import view

mimetypes.add_type("font/woff2", ".woff2")  # Windows nie zna tego typu, a czcionki panelu są w woff2

STATIC = Path(__file__).resolve().parent / "static"
OPERATOR = "operator (panel)"
log = logging.getLogger("foodops.web")

_write_lock = threading.Lock()          # jeden zapis naraz: zdarzenie, zgłoszenie, wersja planu
_drafts: dict[str, m.PlanVersion] = {}  # projekty planu czekające na „Zapisz plan”


# ------------------------------------------------------------ plan i projekt

def _ctx() -> RenderContext:
    return RenderContext.from_inventory(api.get_inventory())


def current() -> dict[str, Any]:
    """Stan magazynu + świeży projekt planu + porównanie z ostatnią zapisaną wersją."""
    st = view.state()
    draft = api.compute_plan(float(setting("FOODOPS_HORIZON_H", "12") or 12))
    _drafts.clear()
    _drafts[draft.draft_id] = draft
    ctx = _ctx()
    saved = view.latest_plan()
    st["draft"] = view.plan_json(draft, ctx)
    st["changes"] = view.changes_json(saved, draft, ctx)
    st["draft_same_as_saved"] = bool(saved) and not st["changes"]["engine"]
    st["saved"] = view.plan_json(saved, ctx) if saved else None
    # Ile partii każdej strefy wstrzymuje bieżący projekt (wstrzymania liczy silnik ze zdarzeń).
    zone_of = {lot_id: lot.zone_id for lot_id, lot in ctx.lots.items()}
    held: dict[str, int] = {}
    for h in draft.holds:
        held[zone_of.get(h.lot_id, "?")] = held.get(zone_of.get(h.lot_id, "?"), 0) + 1
    for z in st["zones"]:
        z["held"] = held.get(z["id"], 0)
    for a in st["alarms"]:
        if a.get("zone"):
            a["held"] = held.get(a["zone"], 0)
    return st


def save_draft(draft_id: str) -> dict[str, Any]:
    draft = _drafts.get(draft_id)
    if draft is None:
        raise ValueError("Ten projekt jest już nieaktualny. Odśwież plan i sprawdź go jeszcze raz.")
    with _write_lock:
        result = api.save_plan(draft)
    if not result.saved:
        return {"ok": False, "message": "Plan nie został zapisany: " + "; ".join(v.message for v in result.violations)}
    _drafts.pop(draft_id, None)
    return {"ok": True, "version": result.version,
            "message": f"Zatwierdzono wersję {result.version} planu. Raport: reports/plan_v{result.version}.md"}


def record(body: dict) -> dict[str, Any]:
    key = str(body.get("key") or uuid.uuid4().hex)
    with _write_lock:
        if body.get("type") == "request":
            target = {"product_group": m.ProductGroup(body["group"])} if body.get("group") else {"product_id": body.get("product")}
            due = body.get("due")
            amount = float(body["qty"]) if body.get("qty") not in (None, "") else None
            result = api.record_request(body.get("recipient"), amount, body.get("unit"),
                                        datetime.fromisoformat(due) if due else None, "panel-" + key, **target)
        else:
            result = api.record_event(body.get("kind"), body.get("target"), OPERATOR, "panel-" + key)
    ok = (result.saved or result.duplicate) and not result.missing_fields
    if result.duplicate:
        msg = "To już było zapisane. Nic nie zdublowano."
    elif ok:
        msg = f"Zapisano {result.record_id}."
    elif result.missing_fields:
        msg = "Brakuje: " + ", ".join(result.missing_fields)
    else:
        msg = result.message or "Nie zapisano."
    return {"ok": ok, "duplicate": result.duplicate, "id": result.record_id, "message": msg}


# ------------------------------------------------------------ agent (ta sama pętla co w Air)

class AgentJob:
    def __init__(self, text: str):
        self.id = uuid.uuid4().hex[:10]
        self.text = text
        self.events: list[dict] = []
        self.done = False
        self.answer: Optional[dict] = None
        self._cond = threading.Condition()
        self._decision: Optional[bool] = None
        self.waiting: Optional[dict] = None

    def push(self, kind: str, **data):
        with self._cond:
            self.events.append({"n": len(self.events), "kind": kind, **data})
            self._cond.notify_all()

    def approve(self, name: str, args: dict, preview: str) -> bool:
        from foodops.agent.tools import TITLES
        with self._cond:
            self._decision = None
            self.waiting = {"tool": name, "title": TITLES.get(name, name), "preview": preview}
        self.push("approval", tool=name, title=TITLES.get(name, name), preview=preview)
        with self._cond:
            ok = self._cond.wait_for(lambda: self._decision is not None, timeout=15 * 60)
            decision = bool(ok and self._decision)
            self.waiting = None
        self.push("decision", ok=decision)
        return decision

    def decide(self, ok: bool):
        with self._cond:
            if self.waiting is None:
                raise ValueError("Agent o nic teraz nie pyta.")
            self._decision = ok
            self._cond.notify_all()


class Agent:
    """Jedna rozmowa panelu (pamięta krótką historię, jak sesja w Air). Jedno polecenie naraz."""

    def __init__(self):
        from foodops.agent.tools import Session
        self.session = Session(operator=OPERATOR)
        self.jobs: dict[str, AgentJob] = {}
        self.busy = threading.Lock()

    def start(self, text: str) -> AgentJob:
        if not self.busy.acquire(blocking=False):
            raise ValueError("Agent jeszcze pracuje nad poprzednim poleceniem.")
        job = AgentJob(text)
        self.jobs = {job.id: job}
        threading.Thread(target=self._run, args=(job,), daemon=True).start()
        return job

    def _run(self, job: AgentJob):
        from foodops.acp.bridge import summary
        from foodops.agent.loop import run
        from foodops.agent.tools import TITLES

        def on_event(kind: str, data: dict):
            if kind == "tool_start":
                job.push("step", id=data["id"], title=TITLES.get(data["name"], data["name"]), state="running")
            elif kind == "tool_end":
                out = data["outcome"]
                job.push("step", id=data["id"], title=TITLES.get(out.name, out.name),
                         state="done" if out.ok else "failed", summary=summary(out))

        self.session.approve = job.approve
        try:
            result = run(job.text, self.session, on_event=on_event)
            job.answer = describe(result)
        except Exception as e:  # model wyłączony, przerwane połączenie: operator ma dalej przyciski
            log.exception("agent")
            job.answer = {"kind": "error", "text": "", "intro": "", "stop": "llm_error", "saved": [],
                          "error": str(e)}
        finally:
            self.session.approve = None
            job.done = True
            job.push("end")
            self.busy.release()


def describe(result) -> dict[str, Any]:
    """Odpowiedź agenta dla panelu: rodzaj + dane do czytelnej karty (surowy tekst 4.2 tylko jako zapas)."""
    from foodops.agent import guard
    from foodops.agent.guard import _clean_procedure_text
    from foodops.agent.tools import TITLES
    rejected = [TITLES.get(o.name, o.name) for o in result.outcomes if o.rejected]
    procedures = []
    for o in result.outcomes:
        if o.name == "search_procedures" and o.ok:
            for h in (o.result or [])[:3]:
                if isinstance(h, m.ProcedureHit):
                    procedures.append({"id": h.procedure_id, "version": h.version, "section": h.section,
                                       "text": _clean_procedure_text(h.text)[1][:700], "line": h.line,
                                       "file": Path(h.path).name})
    counts = None
    if result.plan is not None:
        counts = {"trips": len(result.plan.trips), "shortages": len(result.plan.shortages),
                  "holds": len(result.plan.holds), "version": result.plan.version}
    stop = result.stop_reason
    if stop in ("llm_error", "bad_args", "max_steps"):
        kind = "error"
    elif stop == "refused":
        kind = "refused"
    elif stop == "missing_fields":
        kind = "question"
    elif rejected:
        kind = "rejected"
    elif counts:
        kind = "plan"
    elif procedures:
        kind = "procedure"
    else:
        kind = "text"
    intro = (result.intro or "").strip()
    if kind == "rejected":  # zdanie z kodu zamiast powtórzonego komunikatu
        intro = ""
    elif guard.strict_mode() and kind not in ("refused", "question"):
        # Tryb ścisły (domyślny): operator nie widzi zdań modelu, tylko tekst złożony przez kod (`text`).
        intro = ""
    return {"kind": kind, "intro": intro, "text": result.text, "stop": stop, "saved": result.saved,
            "rejected": rejected, "procedures": procedures, "plan": counts, "error": result.error}


AGENT = Agent()


def model_status() -> dict[str, Any]:
    host = (setting("OLLAMA_HOST", "http://127.0.0.1:11434") or "http://127.0.0.1:11434").rstrip("/")
    model = setting("FOODOPS_MODEL", "qwen3:4b-instruct")
    try:
        with urllib.request.urlopen(host + "/api/tags", timeout=0.8) as r:
            names = [x.get("name", "") for x in json.load(r).get("models", [])]
        wanted = model if ":" in model else model + ":latest"
        return {"ok": wanted in names, "model": model}
    except Exception:
        return {"ok": False, "model": model}


# ------------------------------------------------------------ HTTP

class Handler(BaseHTTPRequestHandler):
    server_version = "FoodOps"

    def log_message(self, fmt, *args):  # cisza w konsoli; błędy idą do loggera
        log.debug(fmt, *args)

    def _send(self, code: int, body: bytes, ctype: str):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, data: Any, code: int = 200):
        self._send(code, json.dumps(data, ensure_ascii=False, default=str).encode("utf-8"),
                   "application/json; charset=utf-8")

    def _body(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}") if n else {}

    def _guard(self, fn):
        try:
            fn()
        except (ValueError, KeyError, TypeError) as e:
            self._json({"ok": False, "message": str(e)}, 400)
        except FileNotFoundError as e:
            self._json({"ok": False, "message": str(e)}, 503)
        except Exception as e:  # nic nie może „wysypać” panelu w trakcie pokazu
            log.exception("błąd panelu")
            self._json({"ok": False, "message": f"Błąd: {e}"}, 500)

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path in ("/", "/index.html"):
            return self._static("index.html")
        if path.startswith("/static/"):
            return self._static(path[len("/static/"):])
        if path == "/api/stan":
            return self._guard(lambda: self._json(current()))
        if path == "/api/model":
            return self._json(model_status())
        if path.startswith("/api/agent/"):
            return self._guard(lambda: self._agent_poll(path.rsplit("/", 1)[-1]))
        self._json({"ok": False, "message": "nie ma takiej strony"}, 404)

    def do_POST(self):
        # Zapisy tylko z naszej strony (ochrona przed żądaniami z innych kart przeglądarki).
        if self.headers.get("X-FoodOps") != "1":
            return self._json({"ok": False, "message": "brak nagłówka panelu"}, 403)
        path = self.path.split("?", 1)[0]
        routes = {
            "/api/podglad": lambda b: view.event_preview(b["kind"], b["target"]),
            "/api/zapis": record,
            "/api/plan/zapisz": lambda b: save_draft(b["draft_id"]),
            "/api/agent": lambda b: {"job": AGENT.start(str(b.get("text", "")).strip() or _empty()).id},
            "/api/agent/zgoda": lambda b: _decide(b),
            "/api/reset": lambda b: _reset(),
        }
        fn = routes.get(path)
        if fn is None:
            return self._json({"ok": False, "message": "nie ma takiej akcji"}, 404)
        self._guard(lambda: self._json(fn(self._body())))

    def _agent_poll(self, job_id: str):
        job = AGENT.jobs.get(job_id)
        if job is None:
            raise ValueError("nie ma takiego polecenia")
        since = int((self.path.split("od=", 1) + ["0"])[1].split("&")[0] or 0)
        self._json({"events": job.events[since:], "done": job.done, "answer": job.answer, "waiting": job.waiting})

    def _static(self, name: str):
        file = (STATIC / name).resolve()
        if STATIC not in file.parents or not file.is_file():
            return self._json({"ok": False, "message": "nie ma takiego pliku"}, 404)
        ctype = mimetypes.guess_type(file.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype.endswith("javascript"):
            ctype += "; charset=utf-8"
        self._send(200, file.read_bytes(), ctype)


def _empty():
    raise ValueError("Napisz polecenie dla agenta.")


def _decide(b: dict) -> dict:
    job = AGENT.jobs.get(str(b.get("job")))
    if job is None:
        raise ValueError("nie ma takiego polecenia")
    job.decide(bool(b.get("ok")))
    return {"ok": True}


def _reset() -> dict:
    from foodops.data_import.loader import reset_demo
    with _write_lock:
        if AGENT.busy.locked():
            raise ValueError("Agent pracuje; poczekaj, aż skończy.")
        reset_demo(ROOT / "data/demo", database_path())
        _drafts.clear()
        AGENT.session.history.clear()
        AGENT.session.pending = None
    return {"ok": True, "message": "Wczytano dane DEMO od nowa."}


def make_server(port: int = 0) -> ThreadingHTTPServer:
    """Serwer na 127.0.0.1. port=0: wolny port (testy)."""
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    return server
