"""Klient lokalnego modelu (Ollama na 127.0.0.1). T19.

Jedno miejsce, które rozmawia z modelem. Pętla agenta zależy tylko od `LLM` (protokół),
więc w testach podstawiamy atrapę modelu bez Ollamy.
"""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from typing import Any, Protocol

log = logging.getLogger(__name__)


@dataclass
class ToolCallRequest:
    name: str
    arguments: dict[str, Any]


@dataclass
class LLMReply:
    content: str = ""
    tool_calls: list[ToolCallRequest] = field(default_factory=list)


def parse_text_tool_calls(content: str, known: set[str]) -> list[ToolCallRequest]:
    """Małe modele czasem wypisują wywołanie jako tekst zamiast natywnego tool call.
    Rozpoznajemy trzy postacie: <tool_call>{...}</tool_call>, {"name":..,"arguments":..} oraz name({...})."""
    import json
    import re

    found: list[ToolCallRequest] = []

    def add(name, args):
        if name in known and isinstance(args, dict):
            found.append(ToolCallRequest(name, args))

    for block in re.findall(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", content, re.S):
        try:
            d = json.loads(block)
            add(d.get("name"), d.get("arguments") or d.get("parameters") or {})
        except ValueError:
            pass
    if not found:
        text = content.strip().strip("`").removeprefix("json").strip()
        if text.startswith("{"):
            try:
                d = json.loads(text)
                add(d.get("name"), d.get("arguments") or d.get("parameters") or {})
            except ValueError:
                pass
    if not found:
        for name, body in re.findall(r"\b([a-z_]+)\s*\(\s*(\{.*?\})\s*\)", content, re.S):
            try:
                add(name, json.loads(body))
            except ValueError:
                pass
    return found


class LLMUnavailable(RuntimeError):
    """Model nie odpowiada (Ollama wyłączona, brak modelu, przekroczony czas). Komunikat jest dla operatora."""


class LLM(Protocol):
    model: str

    def chat(self, messages: list[dict], tools: list[dict]) -> LLMReply: ...


def _env(name: str, default: str) -> str:
    try:
        from dotenv import load_dotenv
        load_dotenv(override=False)
    except ImportError:  # pragma: no cover
        pass
    return os.environ.get(name) or default


class OllamaLLM:
    """Ollama z natywnym tool calling. Limit czasu, 1 ponowna próba, kontekst 8192, bez trybu „thinking”."""

    def __init__(self, model: str | None = None, host: str | None = None, timeout_s: float | None = None):
        self.model = model or _env("FOODOPS_MODEL", "qwen3:4b-instruct")
        self.host = host or _env("OLLAMA_HOST", "http://127.0.0.1:11434")
        self.timeout_s = timeout_s or float(_env("FOODOPS_LLM_TIMEOUT_S", "60"))
        self._client = None

    def _get(self):
        if self._client is None:
            import ollama
            self._client = ollama.Client(host=self.host, timeout=self.timeout_s)
        return self._client

    def chat(self, messages: list[dict], tools: list[dict]) -> LLMReply:
        last: Exception | None = None
        for attempt in (1, 2):
            try:
                resp = self._get().chat(
                    model=self.model, messages=messages, tools=tools, think=False,
                    options={"num_ctx": 8192, "temperature": 0}, keep_alive="30m",
                )
                msg = resp.message
                calls = [ToolCallRequest(c.function.name, dict(c.function.arguments or {}))
                         for c in (msg.tool_calls or [])]
                return LLMReply(content=(msg.content or "").strip(), tool_calls=calls)
            except Exception as e:  # połączenie, czas, brak modelu
                last = e
                log.warning("Ollama: próba %s nieudana: %s", attempt, e)
                if "not found" in str(e).lower() or "does not support tools" in str(e).lower():
                    break  # brak modelu: ponowna próba nic nie da
        raise LLMUnavailable(self._explain(last))

    def _explain(self, e: Exception | None) -> str:
        text = str(e or "")
        if "does not support tools" in text.lower():
            return f"Model {self.model} nie obsługuje wywoływania narzędzi. Wybierz inny model w FOODOPS_MODEL."
        if "not found" in text.lower():
            return f"Brak modelu {self.model} w Ollamie. Pobierz go: ollama pull {self.model}"
        if "timed out" in text.lower() or "timeout" in type(e).__name__.lower():
            return f"Model {self.model} nie odpowiedział w {self.timeout_s:.0f} s."
        return f"Model lokalny nie odpowiada ({self.host}). Uruchom Ollamę: ollama serve"
