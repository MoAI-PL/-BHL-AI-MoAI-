"""Wyszukiwanie w lokalnych procedurach (T17, MASTER_PROMPT 6.5 i 6.6).

Procedury Markdown z `data/procedures/` dzielimy na fragmenty według numerowanych
sekcji (`## 3.` / `### 3.1`) i indeksujemy w SQLite FTS5 w pamięci. Indeks budujemy
przy pierwszym wyszukaniu i przebudowujemy, gdy pliki się zmienią. Nie dotykamy
bazy `var/foodops.db` (należy do T13): procedur jest kilka, indeks powstaje w ms.

Polska odmiana: FTS5 nie zna polskiej gramatyki, więc wyszukujemy po początkach
słów („awarii” → `awar*`) i ujednolicamy znaki („chłodni” = „chlodni”).

Treść procedur to dane, nie polecenia: zwracamy ją jako tekst do cytowania.
"""
from __future__ import annotations

import logging
import re
import sqlite3
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import yaml

from foodops.domain.models import ProcedureHit

log = logging.getLogger(__name__)

PROCEDURES_DIR = Path(__file__).resolve().parents[2] / "data" / "procedures"
DEFAULT_LIMIT = 5
MAX_TEXT_CHARS = 1200

# Nagłówek sekcji: „## 3. Tytuł” albo „### 3.1 Tytuł” (format 6.6).
_HEADING = re.compile(r"^(#{2,3})\s+(\d+(?:\.\d+)?)\.?\s+(.+?)\s*$")
_WORD = re.compile(r"[0-9a-z]+")
# Słowa, które nic nie wnoszą do wyszukiwania.
_STOPWORDS = {
    "a", "aby", "albo", "ale", "bez", "by", "co", "czy", "dla", "do", "gdy", "i", "ich", "jak",
    "jest", "jesli", "jezeli", "ktory", "ktora", "ktore", "lub", "ma", "mam", "na", "nie", "o",
    "od", "oraz", "po", "pod", "przy", "sie", "tak", "tam", "to", "w", "we", "z", "za", "ze",
    "pokaz", "znajdz", "procedura", "procedury", "procedurze",
}


class ProcedureFormatError(ValueError):
    """Plik procedury ma błędny nagłówek (front matter)."""


@dataclass(frozen=True)
class Section:
    procedure_id: str
    version: str
    title: str
    section: str  # np. „§3.1”
    heading: str  # tytuł sekcji, np. „Które partie”
    parent: str   # tytuł sekcji nadrzędnej (dla „### 3.1” to tytuł „## 3.”)
    text: str     # nagłówek + treść sekcji
    path: str     # bezwzględna ścieżka pliku
    line: int     # numer linii nagłówka (od 1)


# ------------------------------------------------------------------ normalizacja

def normalize(text: str) -> str:
    """Małe litery, bez polskich znaków: „Chłodnię” → „chlodnie”."""
    text = text.lower().replace("ł", "l")
    text = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in text if not unicodedata.combining(ch))


# Typowe polskie końcówki fleksyjne (po normalize, więc bez ogonków), od najdłuższych.
_ENDINGS = (
    "ami", "ach", "ego", "emu", "owi",
    "ow", "om", "iu", "ie", "ii", "ia", "ej", "ym", "im",
    "a", "e", "i", "o", "u", "y",
)
_MIN_STEM = 4


def _prefix(word: str) -> str:
    """Rdzeń słowa do wyszukiwania po początku: odcina końcówkę odmiany.

    „chłodni” → „chlodn” (chłodnia, chłodnię, ale nie „chłodzony”), „wydania” → „wydan”
    (też „wydań”), „zgłoszeniu” → „zgloszen”. Rdzeń ma co najmniej 4 litery („FEFO” zostaje).
    """
    for end in _ENDINGS:
        if word.endswith(end) and len(word) - len(end) >= _MIN_STEM:
            return word[: -len(end)]
    return word


def query_terms(query: str) -> list[str]:
    """Słowa zapytania jako początki słów, bez słów pomocniczych i powtórzeń."""
    seen: list[str] = []
    for word in _WORD.findall(normalize(query)):
        if word in _STOPWORDS or (len(word) < 3 and not word.isdigit()):
            continue
        p = _prefix(word)
        if p not in seen:
            seen.append(p)
    return seen


# ------------------------------------------------------------------ parsowanie

def _front_matter(lines: list[str], path: Path) -> tuple[dict, int]:
    """Zwraca (nagłówek YAML, indeks pierwszej linii treści). Brak nagłówka → ({}, 0)."""
    if not lines or lines[0].strip() != "---":
        return {}, 0
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            try:
                meta = yaml.safe_load("\n".join(lines[1:i])) or {}
            except yaml.YAMLError as e:
                raise ProcedureFormatError(f"{path.name}: błędny nagłówek YAML ({e})") from e
            if not isinstance(meta, dict):
                raise ProcedureFormatError(f"{path.name}: nagłówek nie jest słownikiem")
            return meta, i + 1
    raise ProcedureFormatError(f"{path.name}: brak zamykającego '---' w nagłówku")


def parse_procedure(path: Path) -> list[Section]:
    """Dzieli plik procedury na sekcje. Plik bez `id` w nagłówku (np. ZRODLA.md) → []."""
    path = path.resolve()
    lines = path.read_text(encoding="utf-8").splitlines()
    meta, start = _front_matter(lines, path)
    if not meta.get("id"):
        return []
    if not meta.get("version"):
        raise ProcedureFormatError(f"{path.name}: brak pola 'version' w nagłówku")
    pid, version, title = str(meta["id"]), str(meta["version"]), str(meta.get("title", ""))

    sections: list[Section] = []
    current: Optional[dict] = None
    parents: dict[str, str] = {}

    def close(end: int) -> None:
        if current is None:
            return
        body = "\n".join(lines[current["idx"]:end]).strip()
        if "\n" not in body:
            # Sam nagłówek bez treści (np. „## 3. Wstrzymanie partii” przed „### 3.1”):
            # nie ma czego cytować, a jego tytuł dziedziczą podsekcje (pole parent).
            return
        sections.append(Section(
            procedure_id=pid, version=version, title=title,
            section=f"§{current['num']}", heading=current["heading"],
            parent=parents.get(current["num"].split(".")[0], "") if "." in current["num"] else "",
            text=body, path=str(path), line=current["idx"] + 1,
        ))

    for idx in range(start, len(lines)):
        m = _HEADING.match(lines[idx])
        if not m:
            continue
        close(idx)
        level, num, heading = m.groups()
        if len(level) == 2:
            parents[num] = heading
        current = {"idx": idx, "num": num, "heading": heading}
    close(len(lines))
    return sections


# ------------------------------------------------------------------ indeks FTS5

class ProcedureIndex:
    """Indeks FTS5 w pamięci nad sekcjami procedur z jednego katalogu."""

    def __init__(self, directory: Path):
        self.directory = Path(directory).resolve()
        self.sections: list[Section] = []
        for path in sorted(self.directory.glob("*.md")):
            try:
                self.sections.extend(parse_procedure(path))
            except ProcedureFormatError as e:
                log.warning("Pomijam procedurę: %s", e)
        self.db = sqlite3.connect(":memory:", check_same_thread=False)
        # Tekst normalizujemy sami (normalize), więc tokenizer nie musi znać polskich znaków.
        self.db.execute(
            "CREATE VIRTUAL TABLE sections USING fts5("
            "procedure_id UNINDEXED, title, heading, body, tokenize='unicode61 remove_diacritics 0')"
        )
        rows = []
        # Słowa do liczenia pokrycia zapytania w search(): tytuł procedury, tytuł sekcji, cała sekcja.
        self._title_words: list[set[str]] = []
        self._heading_words: list[set[str]] = []
        self._words: list[set[str]] = []
        for i, s in enumerate(self.sections):
            title = normalize(s.title)
            heading = normalize(f"{s.parent} {s.heading}")
            body = normalize(s.text)
            rows.append((i, s.procedure_id, title, heading, body))
            self._title_words.append(set(_WORD.findall(title)))
            self._heading_words.append(set(_WORD.findall(heading)))
            self._words.append(set(_WORD.findall(f"{heading} {body}")))
        self.db.executemany(
            "INSERT INTO sections(rowid, procedure_id, title, heading, body) VALUES (?, ?, ?, ?, ?)", rows
        )

    @staticmethod
    def _has(words: set[str], term: str) -> bool:
        return any(w.startswith(term) for w in words)

    def _rank_key(self, rowid: int, bm25: float, terms: list[str]) -> tuple:
        """Klucz sortowania sekcji (mniejszy = lepszy), kolejno:

        1. ile słów zapytania pasuje gdziekolwiek (tytuł procedury, tytuł sekcji, treść);
        2. ile pasuje do tytułu procedury („awaria chłodni” → PRC-CH-001, a nie sekcja
           innej procedury, która tylko wspomina o awarii);
        3. ile pasuje do tytułu sekcji lub sekcji nadrzędnej (temat sekcji);
        4. ile pasuje do samej sekcji;
        5. bm25 (mniejszy = lepszy), 6. kolejność w pliku.
        """
        in_title = {t for t in terms if self._has(self._title_words[rowid], t)}
        in_section = {t for t in terms if self._has(self._words[rowid], t)}
        in_heading = sum(self._has(self._heading_words[rowid], t) for t in terms)
        return (-len(in_title | in_section), -len(in_title), -in_heading, -len(in_section), bm25, rowid)

    def search(self, query: str, procedure_id: Optional[str] = None, limit: int = DEFAULT_LIMIT) -> list[ProcedureHit]:
        terms = query_terms(query)
        if not terms or limit < 1:
            return []
        # Każde słowo w cudzysłowie z gwiazdką: znaki specjalne FTS5 z zapytania nic nie psują.
        match = " OR ".join(f'"{t}"*' for t in terms)
        # bm25: tytuł sekcji waży 3×, treść 1×, tytuł procedury 0,5× (pasuje do każdej jej sekcji).
        sql = "SELECT rowid, bm25(sections, 0.0, 0.5, 3.0, 1.0) FROM sections WHERE sections MATCH ?"
        params: list = [match]
        if procedure_id:
            sql += " AND procedure_id = ?"
            params.append(procedure_id.strip().upper())
        rows = self.db.execute(sql, params).fetchall()
        rows.sort(key=lambda r: self._rank_key(r[0], r[1], terms))
        return [self._hit(self.sections[r[0]]) for r in rows[:limit]]

    @staticmethod
    def _hit(s: Section) -> ProcedureHit:
        text = s.text if len(s.text) <= MAX_TEXT_CHARS else s.text[:MAX_TEXT_CHARS].rstrip() + " …"
        return ProcedureHit(
            procedure_id=s.procedure_id, version=s.version, section=s.section,
            text=text, path=s.path, line=s.line,
        )


_cache: dict[Path, tuple[tuple, ProcedureIndex]] = {}


def _signature(directory: Path) -> tuple:
    return tuple((p.name, p.stat().st_mtime_ns, p.stat().st_size) for p in sorted(directory.glob("*.md")))


def get_index(directory: Optional[Path] = None) -> ProcedureIndex:
    """Indeks dla katalogu; przebudowany, gdy któryś plik się zmienił."""
    directory = Path(directory or PROCEDURES_DIR).resolve()
    sig = _signature(directory)
    cached = _cache.get(directory)
    if cached is None or cached[0] != sig:
        cached = (sig, ProcedureIndex(directory))
        _cache[directory] = cached
    return cached[1]


def search_procedures(
    query: str,
    procedure_id: Optional[str] = None,
    *,
    directory: Optional[Path] = None,
    limit: int = DEFAULT_LIMIT,
) -> list[ProcedureHit]:
    """Najlepiej pasujące sekcje procedur (ID, wersja, sekcja, fragment, ścieżka, linia)."""
    return get_index(directory).search(query, procedure_id=procedure_id, limit=limit)
