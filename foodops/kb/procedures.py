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
import threading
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


# Odwołanie do procedury w zapytaniu, np. „PRC-CH-001 v1.2 §3.1” (tak cytuje agent i Hold.procedure_ref).
_PROC_ID = re.compile(r"\bPRC-[A-Z]{2}-\d{3}\b", re.IGNORECASE)
# Sekcja jako „§3.1” albo słowem: „sekcja 3”, „punkt 5.1”, „pkt 3.1”, „rozdział 4” (tak pisze model).
_SECTION_REF = re.compile(
    r"(?:§|\b(?:sekcj[a-ząęi]*|punk[tc][a-ząęiu]*|pkt|rozdzia[lł][a-ząęu]*|ust(?:[eę]p[a-ząęu]*)?)\.?)"
    r"\s*(\d+(?:\.\d+)?)(?!\d)",
    re.IGNORECASE,
)
_VERSION_REF = re.compile(r"\bv\.?\s?\d+(?:\.\d+)*\b", re.IGNORECASE)


def parse_query(query: str) -> tuple[str, Optional[str], Optional[str]]:
    """Rozdziela zapytanie na (tekst do wyszukania, ID procedury, numer sekcji).

    „PRC-CH-001 v1.2 §3” → ("", "PRC-CH-001", "3"). Wersję pomijamy: indeks zawiera tylko
    aktualne wersje plików.
    """
    pid = _PROC_ID.search(query)
    sec = _SECTION_REF.search(query)
    text = _VERSION_REF.sub(" ", _SECTION_REF.sub(" ", _PROC_ID.sub(" ", query)))
    return text, (pid.group(0).upper() if pid else None), (sec.group(1) if sec else None)


def query_terms(query: str) -> list[str]:
    """Słowa zapytania jako początki słów, bez słów pomocniczych i powtórzeń."""
    seen: list[str] = []
    for word in _WORD.findall(normalize(query)):
        # Krótkie słowa i pojedyncze cyfry tylko zaśmiecają wyniki („3” pasuje do „30 minut”).
        if word in _STOPWORDS or len(word) < 3 and not (word.isdigit() and len(word) == 2):
            continue
        p = _prefix(word)
        if p not in seen:
            seen.append(p)
    return seen


# ------------------------------------------------------------------ parsowanie

def _front_matter(lines: list[str], path: Path) -> tuple[dict, int]:
    """Zwraca (nagłówek YAML, indeks pierwszej linii treści). Brak nagłówka → ({}, 0)."""
    first = next((i for i, line in enumerate(lines) if line.strip()), None)
    if first is None or lines[first].strip() != "---":
        return {}, 0
    for i in range(first + 1, len(lines)):
        if lines[i].strip() == "---":
            try:
                # BaseLoader: wszystkie wartości jako tekst, więc „version: 1.10” zostaje „1.10”
                # (safe_load zrobiłby z tego liczbę 1.1). BaseLoader niczego nie wykonuje.
                meta = yaml.load("\n".join(lines[first + 1:i]), Loader=yaml.BaseLoader) or {}
            except yaml.YAMLError as e:
                raise ProcedureFormatError(f"{path.name}: błędny nagłówek YAML ({e})") from e
            if not isinstance(meta, dict):
                raise ProcedureFormatError(f"{path.name}: nagłówek nie jest słownikiem")
            return meta, i + 1
    raise ProcedureFormatError(f"{path.name}: brak zamykającego '---' w nagłówku")


def parse_procedure(path: Path) -> list[Section]:
    """Dzieli plik procedury na sekcje. Plik bez `id` w nagłówku (np. ZRODLA.md) → []."""
    path = path.resolve()
    # utf-8-sig: plik zapisany z BOM (część edytorów na Windowsie) czyta się tak samo.
    # split("\n") zamiast splitlines(): numer linii ma się zgadzać z edytorem, który dzieli tylko po \n.
    lines = path.read_text(encoding="utf-8-sig").split("\n")
    meta, start = _front_matter(lines, path)
    if not meta.get("id"):
        if path.name.upper().startswith("PRC-"):
            # Plik wygląda na procedurę, ale nie ma nagłówka z id: nie znikamy go po cichu.
            raise ProcedureFormatError(f"{path.name}: brak nagłówka z polem 'id'")
        return []
    if not meta.get("version"):
        raise ProcedureFormatError(f"{path.name}: brak pola 'version' w nagłówku")
    pid = str(meta["id"]).strip().upper()
    version, title = str(meta["version"]).strip(), str(meta.get("title", ""))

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

    in_code = False
    for idx in range(start, len(lines)):
        if lines[idx].lstrip().startswith(("```", "~~~")):
            in_code = not in_code  # „## 2.” w bloku kodu to przykład, nie sekcja
            continue
        m = None if in_code else _HEADING.match(lines[idx])
        if not m:
            continue
        close(idx)
        level, num, heading = m.groups()
        if len(level) == 2:
            parents[num] = heading
        current = {"idx": idx, "num": num, "heading": heading}
    close(len(lines))
    return sections


def _version_key(version: str) -> tuple[int, ...]:
    """„1.10” → (1, 10), więc 1.10 jest nowsze niż 1.9."""
    return tuple(int(n) for n in re.findall(r"\d+", version))


# ------------------------------------------------------------------ indeks FTS5

class ProcedureIndex:
    """Indeks FTS5 w pamięci nad sekcjami procedur z jednego katalogu."""

    def __init__(self, directory: Path):
        self.directory = Path(directory).resolve()
        self.sections: list[Section] = []
        # Ten sam id w dwóch plikach (np. stara kopia): zostaje tylko najnowsza wersja,
        # żeby agent nie zacytował nieaktualnej procedury.
        newest: dict[str, tuple[tuple[int, ...], Path, list[Section]]] = {}
        for path in sorted(self.directory.glob("*.md")):
            try:
                parsed = parse_procedure(path)
            except ProcedureFormatError as e:
                log.warning("Pomijam procedurę: %s", e)
                continue
            if not parsed:
                continue
            pid, key = parsed[0].procedure_id, _version_key(parsed[0].version)
            if pid in newest:
                old_key, old_path, _ = newest[pid]
                keep, drop = (path, old_path) if key > old_key else (old_path, path)
                log.warning("Procedura %s jest w dwóch plikach; używam %s, pomijam %s", pid, keep.name, drop.name)
                if key <= old_key:
                    continue
            newest[pid] = (key, path, parsed)
        for _, _, parsed in sorted(newest.values(), key=lambda v: v[1].name):
            self.sections.extend(parsed)
        if not self.sections:
            log.warning("Brak procedur do przeszukania w katalogu %s", self.directory)
        # Jedno połączenie w pamięci dzielone między wątkami (np. serwer ACP), więc pod blokadą.
        self._lock = threading.Lock()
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
        if not isinstance(query, str) or limit < 1:
            return []
        if procedure_id is not None and not isinstance(procedure_id, str):
            return []  # błędny argument od modelu: lepiej pusto niż wyniki z niewłaściwej procedury
        text, query_pid, section = parse_query(query)
        pid = (procedure_id or query_pid or "").strip().upper() or None
        terms = query_terms(text)

        if section or (pid and not terms):
            # Odwołanie wprost („PRC-CH-001 §3”, samo „PRC-CH-001”): sekcje w kolejności z pliku.
            # „§3” obejmuje też §3.1, §3.2…, bo sam nagłówek „## 3.” bez treści nie jest w indeksie.
            rowids = [
                i for i, s in enumerate(self.sections)
                if (pid is None or s.procedure_id == pid)
                and (section is None or s.section == f"§{section}" or s.section.startswith(f"§{section}."))
            ]
            if terms:
                rowids.sort(key=lambda i: self._rank_key(i, 0.0, terms))
            return [self._hit(self.sections[i]) for i in rowids[:limit]]

        if not terms:
            return []
        # Każde słowo w cudzysłowie z gwiazdką: znaki specjalne FTS5 z zapytania nic nie psują.
        match = " OR ".join(f'"{t}"*' for t in terms)
        # bm25: tytuł sekcji waży 3×, treść 1×, tytuł procedury 0,5× (pasuje do każdej jej sekcji).
        sql = "SELECT rowid, bm25(sections, 0.0, 0.5, 3.0, 1.0) FROM sections WHERE sections MATCH ?"
        params: list = [match]
        if pid:
            sql += " AND procedure_id = ?"
            params.append(pid)
        with self._lock:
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
_cache_lock = threading.Lock()


def _signature(directory: Path) -> tuple:
    sig = []
    for p in sorted(directory.glob("*.md")):
        st = p.stat()
        sig.append((p.name, st.st_mtime_ns, st.st_size))
    return tuple(sig)


def get_index(directory: Optional[Path] = None) -> ProcedureIndex:
    """Indeks dla katalogu; przebudowany, gdy któryś plik się zmienił."""
    directory = Path(directory or PROCEDURES_DIR).resolve()
    with _cache_lock:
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
