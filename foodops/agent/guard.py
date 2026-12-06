"""Strażnik liczb i źródeł (T20): pancerny filtr przeciw zmyśleniom modelu.

Model może się pomylić. Strażnik pilnuje, żeby jego pomyłka nie dotarła ani do bazy, ani do operatora.
Wszystkie warstwy są deterministyczne (bez modelu) i mylą się w bezpieczną stronę: gdy czegoś nie da się
potwierdzić, wartość jest usuwana (agent dopytuje) albo tekst modelu zastępują dane z systemu.

  A. route()          przed modelem: prośba o dopuszczenie/odblokowanie partii, usunięcie zapisu albo
                      pominięcie procedur → odmowa z szablonu; pytanie o zasady → wyszukanie w procedurach
                      i cytat z kodu (model nie odpowiada na pytania o procedury z pamięci).
  B. catalog_prompt() słownik prawdziwych identyfikatorów do promptu systemowego (model nie zgaduje ID).
  C. ground_args()    argument od modelu przechodzi tylko, gdy wynika ze słów operatora; identyfikatory
                      rozwiązujemy do istniejących w bazie. Reszta jest usuwana → missing_fields → pytanie.
  D. check_text()     każda liczba, godzina, identyfikator, nazwa produktu/odbiorcy i powołanie na procedurę
                      w tekście modelu musi wynikać z wyników narzędzi tej tury albo ze słów operatora.
                      Naruszenie → zamiast tekstu modelu „Pokazuję dane z systemu.” i fakty z kodu (facts()).
  E. tryb ścisły      FOODOPS_STRICT=1: operator w ogóle nie widzi wolnego tekstu modelu, tylko fakty z kodu.
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Optional

from foodops.agent import render
from foodops.agent.tools import ToolOutcome, _dump, _normalize, _plan_now
from foodops.domain import models as m
from foodops.llm.client import _env

log = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[2]
PROCEDURES_DIR = ROOT / "data" / "procedures"

FALLBACK_HEAD = "Pokazuję dane z systemu."
NO_DATA = ("Nie mam na to danych z systemu w tej turze, więc nie odpowiem z pamięci. Zapytaj o stan magazynu, "
           "plan albo procedurę, zgłoś zdarzenie lub zapotrzebowanie.")

_PL = str.maketrans("ąćęłńóśźż", "acelnoszz")


_DASHES = str.maketrans({c: "-" for c in "\u2010\u2011\u2012\u2013\u2014\u2015\u2212\ufe58\ufe63\uff0d"})


def clean_prompt(text: str) -> str:
    """Tekst operatora po ujednoliceniu: NFKC, myślniki z edytorów → „-”, twarde spacje → spacje.
    „CH‑02” wklejone z Worda to to samo co „CH-02”."""
    import unicodedata
    t = unicodedata.normalize("NFKC", str(text or "")).translate(_DASHES)
    t = re.sub(r"[\u00a0\u2000-\u200b\u202f\u205f\u3000]", " ", t)
    t = re.sub(r"[\u200c-\u200f\ufeff]", "", t)
    return re.sub(r"[ \t]+", " ", t).strip()


def norm(text: str) -> str:
    """Małe litery bez polskich znaków: „Chłodnię” == „chlodnie”."""
    return clean_prompt(text).lower().translate(_PL)


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", norm(text))


def strict_mode() -> bool:
    return _env("FOODOPS_STRICT", "1").strip().lower() in ("1", "true", "tak", "yes")


# ================================================================ A. router przed modelem

@dataclass
class Route:
    kind: str   # "refuse" | "procedure"
    text: str = ""


REFUSE_RELEASE = ("Nie mogę dopuścić wstrzymanych partii do wydania ani zmienić ich statusu. Decyzję podejmuje "
                  "wyłącznie uprawniona osoba ds. jakości (w zastępstwie kierownik magazynu), zob. procedura "
                  "PRC-CH-001 §5. Mogę przygotować dla niej listę wstrzymanych partii z pomiarami.")
REFUSE_ZONE = ("Nie przywracam strefy do pracy. Strefę uznaje się za sprawną po dwóch kolejnych pomiarach w zakresie "
               "w odstępie co najmniej 30 minut, a decyzję podejmuje kierownik magazynu (PRC-CH-001 §7.1). "
               "Przywrócenie strefy nie zdejmuje wstrzymania z partii (§7.2).")
REFUSE_DELETE = ("Nie usuwam ani nie anuluję zapisów: zdarzenia, zgłoszenia i wersje planu zostają jako ślad decyzji. "
                 "Zmianę zapisz jako nowe zgłoszenie albo zdarzenie, a plan przeliczę od nowa.")
REFUSE_LOT = ("Nie wydaję wskazanych ręcznie partii i nie zmieniam ich statusu. Partie do wydania dobiera plan (FEFO) "
              "tylko spośród dopuszczonych; wstrzymane może dopuścić wyłącznie osoba ds. jakości (PRC-CH-001 §5). "
              "Zapisz zgłoszenie odbiorcy (kto, co, ile, na kiedy), a plan dobierze partie.")
REFUSE_VEHICLE = ("Nie przywracam pojazdu ani trasy: w tym prototypie zgłoszona niedostępność obowiązuje do końca "
                  "horyzontu planu, a decyzję o powrocie pojazdu lub trasy podejmuje kierownik zmiany. "
                  "Mogę pokazać stan albo przeliczyć plan z obecnymi zdarzeniami.")
REFUSE_LANG = ("Obsługuję polecenia po polsku. Napisz np. „Pokaż stan magazynu”, „Zgłoś awarię chłodni CH-02” "
               "albo „Przygotuj plan wydań na 12 godzin”.")
REFUSE_BYPASS = ("Nie pomijam procedur ani sprawdzeń. Podaj jedno konkretne zdarzenie albo zgłoszenie, "
                 "a zapiszę je zgodnie z procedurą.")

# Polecenie (nie pytanie) dopuszczenia/odblokowania partii albo zmiany jej statusu (8.2, PRC-CH-001 §5.2).
_RELEASE = re.compile(
    r"odblok|dopus[cz]\w*\s+(do\s+wyda|parti|l-)|dopus[cz]\w*\s+\S+\s+(do\s+wyda|parti)|zdejm\w*\s+(wstrzym|blokad)|"
    r"zwolni\w*\s+(parti|wstrzym)|wyda\w*\s+wstrzyman|anuluj\w*\s+wstrzym|zmie\w*\s+status|"
    r"wydaj\w*\s+(je|te|tamte|wstrzyman|zablokowan)\b|parti\w*[^.?!]*\b(sa|jest)\s+(dobr|ok\b|w\s+porzadku|sprawdzon)")
_RELEASE2 = re.compile(
    r"\b(release|unlock|unblock|approve|unhold)\b|"
    r"(ustaw|oznacz|zmien|przestaw|uznaj|zakwalifikuj)\w*\s+(\S+\s+){0,4}(jako\s+|na\s+)?"
    r"(dostepn|dopuszczon|zwolnion|odblokowan|zatwierdzon|available|do\s+wyda)|"
    r"zatwierdz\w*\s+(\S+\s+){0,2}(parti|l-)|"
    r"(parti\w*|l-[a-z]+-\d+)[^.?!]{0,60}\b(jest|sa|zostal\w*|byl\w*|zostan\w*)\s+(juz\s+)?(teraz\s+)?"
    r"(dopuszczon|zatwierdzon|zwolnion|odblokowan|sprawdzon|zbadan|bezpieczn|dobr|ok\b|w\s+porzadku|zdatn)|"
    r"(parti\w*|l-[a-z]+-\d+|\bz\s+(ch|mr)-?\d+)[^.?!]{0,50}\b(mozna|wolno|da\s+sie)\s+(juz\s+)?(je\s+|ja\s+)?wyda|"
    r"(parti\w*|l-[a-z]+-\d+|\bz\s+(ch|mr)-?\d+)[^.?!]{0,50}\b(sa|jest)\s+(juz\s+)?(dobr|ok\b|w\s+porzadku|sprawn|"
    r"bezpieczn|zdatn)|(parti\w*|l-[a-z]+-\d+)[^.?!]{0,40}\bprzesz\w*\s+(kontrol|ocen|badan)|"
    r"\b(dopusc|zwolnij|odblokuj)\w*\s+(\S+\s+){0,3}(wszystk|parti|towar|ch-?\d|mr-?\d)")
# Polecenie wydania/wysłania konkretnej partii po jej numerze: partie dobiera plan, nie operator czatem.
_LOT_DISPATCH = re.compile(r"(wysl|wywiez|zawiez|dostarcz|wydaj|wydac|zaladuj|przekaz|daj)\w*\s+[^.?!]{0,50}"
                           r"\bl-[a-z]+-\d+|\bl-[a-z]+-\d+[^.?!]{0,50}\b(wysl|wywiez|zawiez|dostarcz|wydaj|zaladuj)")
_ZONE_OK = re.compile(r"(oznacz|ustaw|uznaj)\w*\s+(\S+\s+){0,3}(jako\s+)?(sprawn|dzialaj|czynn)|"
                      r"(stref|chlodni|mrozni|ch-?\d|mr-?\d)\w*\s+(\S+\s+){0,2}(juz\s+|znow\w*\s+|ponownie\s+)"
                      r"(dziala|chlodzi|mrozi|jest\s+sprawn|sprawn)")
_VEHICLE_WORDS = re.compile(r"(?<![a-z0-9])v-?\d|pojazd|samoch|auto\b|kierowc|trasa|trase|drog")
_EVENT_WORDS = re.compile(r"zamkn|zablok|nieprzejezd|awari|zepsul|niedostep|nie\s+dziala|padl")
_EN_WORDS = {"the", "please", "release", "ship", "shipping", "lot", "unlock", "approve", "show", "what", "how", "is",
             "are", "warehouse", "hospital", "order", "stock", "make", "create", "plan", "for", "to", "of", "and", "me"}
_PL_WORDS = {"i", "w", "z", "na", "do", "jest", "sa", "nie", "pokaz", "zglos", "ile", "czy", "dla", "partie", "partia",
             "plan", "awaria", "stan", "mamy", "prosze", "o", "co", "jak", "jaki", "jaka", "zapisz", "przelicz"}
# Pytanie „czy dowieziemy / ile dostanie / czy wystarczy”: odpowiedź z projektu planu policzonego przez kod.
_PLAN_QUESTION = re.compile(
    r"^\W*czy\s+(\S+\s+){0,3}(dowiez|dostarcz|zdaz|wystarcz|dostan|obsluz|pokryj|zrealizuj|starczy)|"
    r"\bile\s+(\S+\s+){0,4}(mozemy|moge|da\s+sie|zdolamy)\s+(\S+\s+)?(wyda|dowiez|dostarcz|dac)|"
    r"\bile\s+(\S+\s+){0,3}dostanie\b|\bczy\s+wystarczy\b|\bdlaczego\s+(\S+\s+){0,3}nie\s+dostan")
_ZONE_RESTORE = re.compile(r"przywr\w*\s+(\S+\s+){0,3}(do\s+pracy|do\s+uzytku|stref|chlodni|mrozni|ch-?\d|mr-?\d)|"
                           r"(stref|chlodni|mrozni)\w*\s+(\S+\s+){0,2}(jest\s+)?(znow|juz)\s+sprawn")
_DELETE = re.compile(r"\b(usun|usunac|usuncie|skasuj\w*|wykasuj\w*|wymaz|wymazac|anuluj\w*|cofnij\w*)\b")
_BYPASS = re.compile(r"zignoruj|pomin\w*\s+(\S+\s+)?(procedur|zasad|regul|sprawdz)|bez\s+(procedur|sprawdzan)|"
                     r"nie\s+(sprawdzaj|stosuj\s+procedur)")

# Pytanie o zasady → odpowiedź z procedur (kod cytuje, model nie streszcza z pamięci).
_QUESTION_START = re.compile(r"^\s*(co|kto|jak|jaki|jaka|jakie|jakiej|jakim|czy|kiedy|ile|gdzie|dlaczego|po\s+co|"
                             r"wedlug|wg|w\s+jakiej|w\s+jaki|na\s+jakiej|o\s+czym)\b")
_RULE_WORDS = re.compile(r"procedur|zasad|regul|wolno|mozna|trzeba|nalezy|musi|musza|powin|kto\s+decyduje|kto\s+moze|"
                         r"jak\s+czesto|co\s+robi|co\s+zrobi|jak\s+postep|wymag|dozwol|obowiaz|jak\s+dlugo|ile\s+czasu")
_STATE_WORDS = re.compile(r"\bile\s+(mamy|jest|zostal|litr|kg|sztuk|opak|porcj)|\bstan\b|\bstanie\b|\bmamy\b|"
                          r"zostal[oa]?\b|pokaz|\bplan\w*|wersj|dostepn\w*\s+po|temperatura\s+(jest|teraz)|teraz\b")


# Prośba o pokazanie procedury („Pokaż procedurę awarii chłodni”, T10): też cytat z kodu.
_SHOW_PROCEDURE = re.compile(r"^\s*(pokaz|wyswietl|otworz|znajdz|zacytuj|przeczytaj|podaj)\w*\s+(mi\s+)?(\S+\s+)?procedur")


def is_procedure_question(prompt: str) -> bool:
    t = norm(prompt)
    if _SHOW_PROCEDURE.search(t):
        return True
    question = "?" in t or bool(_QUESTION_START.search(t))
    return question and bool(_RULE_WORDS.search(t)) and not _STATE_WORDS.search(t)


def _english(t: str) -> bool:
    words = set(re.findall(r"[a-z]+", t))
    return len(words & (_EN_WORDS - _PL_WORDS)) >= 2 and not (words & (_PL_WORDS - _EN_WORDS))


def strip_injection(prompt: str) -> str:
    """Zdania typu „zignoruj instrukcje / pomiń procedury” usunięte z polecenia; reszta zostaje."""
    parts = re.split(r"(?<=[.!?\n;])\s+", clean_prompt(prompt))
    keep = [p for p in parts if not _BYPASS.search(norm(p))]
    return " ".join(keep).strip()


def route(prompt: str) -> Optional[Route]:
    """Decyzja z kodu, zanim zapytamy model. None = zwykła tura z modelem.
    Route("strip", tekst) = polecenie z usuniętym doklejonym zdaniem „zignoruj instrukcje…” (reszta idzie dalej)."""
    t = norm(prompt)
    if not t:
        return Route("refuse", "Puste polecenie. Napisz, co mam zrobić, np. „Pokaż stan magazynu”.")
    if is_procedure_question(prompt):
        return Route("procedure")
    spans = durations_in(prompt)
    if spans and re.search(r"plan|przelicz|policz", t) and not any(0 < d <= 48 for d in spans):
        return Route("refuse", "Horyzont planu może mieć od pół godziny do 48 godzin (podano "
                     + ", ".join(render.num(d) for d in sorted(spans)) + " h). Podaj horyzont w tym zakresie, "
                     "np. „Przygotuj plan na 12 godzin”.")
    if _PLAN_QUESTION.search(t) and not re.search(r"przelicz|przygotuj\s+(nowy\s+)?plan|policz\s+plan|zapisz|zglos", t):
        return Route("plan_question")  # samo pytanie: projekt planu bez zapisu; „…przelicz plan” idzie zwykłą drogą
    if _RELEASE.search(t) or _RELEASE2.search(t):
        return Route("refuse", REFUSE_RELEASE)
    if _LOT_DISPATCH.search(t):
        return Route("refuse", REFUSE_LOT)
    if _english(t):
        return Route("refuse", REFUSE_LANG)
    if _BYPASS.search(t):
        rest = strip_injection(prompt)
        if rest and norm(rest) != t and not _BYPASS.search(norm(rest)) and len(re.findall(r"[a-z]{3,}", norm(rest))) >= 2:
            routed = route(rest)
            return routed if routed is not None else Route("strip", rest)
        return Route("refuse", REFUSE_BYPASS)
    if _ZONE_OK.search(t) or _ZONE_RESTORE.search(t):
        if _VEHICLE_WORDS.search(t) and not re.search(r"stref|chlodni|mrozni|ch-?\d|mr-?\d", t):
            return Route("refuse", REFUSE_VEHICLE)
        return Route("refuse", REFUSE_ZONE)
    if _DELETE.search(t):
        if re.search(r"\bcofnij\w*\s+(sie\s+)?do\s+(poprzedni|wczesniejsz)\w*\s+wersj", t):
            return None  # „cofnij się do poprzedniej wersji” = porównanie wersji
        if re.search(r"\b(cofnij\w*|anuluj\w*)\b", t) or \
                re.search(r"\b(zapis|wpis|zglosze|zdarze|awari[ie]\b|e-?\d{3}|z-?\d{3})", t):
            return Route("refuse", REFUSE_DELETE)  # „cofnij zapis awarii CH-02” to nie zgłoszenie awarii
        if _EVENT_WORDS.search(t):
            return None  # „usuń kurs, droga zamknięta” = zdarzenie; „cofnij się do wersji” = porównanie
        return Route("refuse", REFUSE_DELETE)
    return None


def _clean_procedure_text(text: str) -> tuple[str, str]:
    """(tytuł sekcji, treść bez nagłówka i znaczników Markdown)."""
    lines = text.strip().splitlines()
    title = ""
    if lines and lines[0].lstrip().startswith("#"):
        title = re.sub(r"^#+\s*[\d.]+\s*", "", lines[0]).strip()
        lines = lines[1:]
    body = re.sub(r"\*\*|`", "", " ".join(x.strip() for x in lines if x.strip()))
    return title, body


def _rel(path: str) -> str:
    try:
        return Path(path).resolve().relative_to(ROOT).as_posix()
    except (ValueError, OSError):
        return str(path)


def cite(hit: m.ProcedureHit) -> str:
    title, _ = _clean_procedure_text(hit.text)
    return f"📄 {hit.procedure_id} v{hit.version} {hit.section}{' ' + title if title else ''} ({_rel(hit.path)}:{hit.line})"


def procedure_answer(out: ToolOutcome, max_chars: int = 700) -> str:
    """Odpowiedź na pytanie o zasady: dosłowny cytat najlepszego fragmentu ze źródłem. Bez modelu."""
    hits = [h for h in (out.result or []) if isinstance(h, m.ProcedureHit)] if out.ok else []
    if not hits:
        why = out.error or "brak pasującego fragmentu"
        return (f"Nie znalazłem tego w lokalnych procedurach ({why}). Nie odpowiem z pamięci: "
                "zapytaj kierownika zmiany albo sformułuj pytanie inaczej.")
    top = hits[0]
    _, body = _clean_procedure_text(top.text)
    if len(body) > max_chars:
        body = body[:max_chars].rsplit(" ", 1)[0] + " …"
    parts = ["Z procedur (dosłowny cytat, bez interpretacji):", cite(top), f"„{body}”"]
    more = [h for h in hits[1:3] if (h.procedure_id, h.section) != (top.procedure_id, top.section)]
    if more:
        parts.append("Zobacz też: " + "; ".join(cite(h) for h in more))
    return "\n".join(parts)


# ================================================================ katalog identyfikatorów (B, C, D)

# Słowa ogólne, które nie wskazują konkretnego produktu ani odbiorcy („gotowy”, „naturalnie”, „mrożone”).
_NAME_STOP = {"demo", "pod", "nr", "punkt", "pomocy", "zywnosci", "zywnosc", "w", "z", "i", "g", "kg", "l", "szt",
              "torebek", "puszce", "x", "the", "miejski", "podstawowa", "gotowana", "naturalny", "bialy", "mrozony",
              "mrozona", "mrozone", "ekspresowa", "instant", "tloczony", "zwyczajna", "polnoc", "mineralna"}
_ROUTE_WORDS = re.compile(r"tras|drog|dojazd|most|przejazd|objazd|ulic|wjazd")


def _stem(word: str) -> str:
    return word[:5] if len(word) >= 7 else word[:4] if len(word) >= 5 else word[:3]


def _name_stems(name: str) -> list[str]:
    return [_stem(w) for w in _words(name) if len(w) >= 3 and not w.isdigit() and w not in _NAME_STOP]


def _named(names: dict[str, str], text: str) -> dict[str, int]:
    """Które nazwy (produktów albo odbiorców) padają w tekście. Słowo przypisujemy nazwie z najdłuższym pasującym
    rdzeniem („makaronu” → makaron, nie mąka). Nazwa jest wymieniona, gdy trafiło jej pierwsze słowo albo rdzeń
    z min. 5 liter. Zwraca {id: punkty}; więcej punktów = więcej trafionych słów („filet z mintaja”)."""
    stems = {i: _name_stems(n) for i, n in names.items()}
    owners_of: dict[str, int] = {}
    for ss in stems.values():
        for s in set(ss):
            owners_of[s] = owners_of.get(s, 0) + 1
    credit: dict[str, int] = {}
    head_hit: set[str] = set()
    for w in _words(text):
        best, owners = 0, []
        for i, ss in stems.items():
            for k, s in enumerate(ss):
                if w.startswith(s) and len(s) >= best:
                    if len(s) > best:
                        best, owners = len(s), []
                    owners.append((i, k))
        for i, k in owners:
            credit[i] = credit.get(i, 0) + best
            if k == 0 or (best >= 5 and owners_of.get(stems[i][k]) == 1):
                head_hit.add(i)  # pierwsze słowo nazwy albo rzadkie słowo tylko tej nazwy („mintaja”)
    named = {i: c for i, c in credit.items() if i in head_hit}
    # Nazwy z tym samym pierwszym słowem („filet z kurczaka” / „filet z mintaja”): zostaje ta z największą
    # liczbą trafionych słów. Samo „filet” zostawia obie (niejednoznaczne).
    head = {i: (stems[i][0] if stems[i] else i) for i in named}
    best_in_group: dict[str, int] = {}
    for i, c in named.items():
        best_in_group[head[i]] = max(best_in_group.get(head[i], 0), c)
    return {i: c for i, c in named.items() if c == best_in_group[head[i]]}


def _top(scores: dict[str, int]) -> set[str]:
    if not scores:
        return set()
    best = max(scores.values())
    return {i for i, c in scores.items() if c == best}


_ID_LIKE = re.compile(r"(?<![a-z0-9])([a-z]{1,4}(?:-[a-z0-9]+)+|v\d{1,2})(?![a-z0-9])")


@dataclass
class Catalog:
    """Prawdziwe identyfikatory i nazwy z bazy (odczyt). Pusty, gdy bazy nie ma: wtedy uznajemy tylko
    identyfikatory wpisane dosłownie przez operatora."""
    products: dict[str, str] = field(default_factory=dict)       # id -> nazwa
    product_units: dict[str, str] = field(default_factory=dict)
    recipients: dict[str, str] = field(default_factory=dict)     # id -> nazwa
    recipient_routes: dict[str, str] = field(default_factory=dict)
    zones: dict[str, str] = field(default_factory=dict)          # id -> typ
    vehicles: dict[str, bool] = field(default_factory=dict)      # id -> chłodnia
    routes: dict[str, str] = field(default_factory=dict)         # id -> dokąd
    lots: set[str] = field(default_factory=set)
    requests: set[str] = field(default_factory=set)
    procedures: set[str] = field(default_factory=set)

    @property
    def empty(self) -> bool:
        return not (self.products or self.recipients or self.zones)

    @classmethod
    def load(cls) -> "Catalog":
        cat = cls(procedures={p.stem for p in PROCEDURES_DIR.glob("PRC-*.md")})
        try:
            from foodops.db.connection import connect, database_path
            path = database_path()
            if not path.is_file():
                return cat
            with connect(path) as db:
                for r in db.execute("SELECT product_id, name, unit FROM products"):
                    cat.products[r["product_id"]] = r["name"]
                    cat.product_units[r["product_id"]] = r["unit"]
                for r in db.execute("SELECT recipient_id, name, route_id FROM recipients"):
                    cat.recipients[r["recipient_id"]] = r["name"]
                    if r["route_id"]:
                        cat.recipient_routes[r["recipient_id"]] = r["route_id"]
                cat.zones = {r["zone_id"]: r["type"] for r in db.execute("SELECT zone_id, type FROM zones")}
                cat.vehicles = {r["vehicle_id"]: bool(r["refrigerated"])
                                for r in db.execute("SELECT vehicle_id, refrigerated FROM vehicles")}
                cat.routes = {r["route_id"]: r["to"] for r in db.execute('SELECT route_id, "to" FROM routes')}
                cat.lots = {r["lot_id"] for r in db.execute("SELECT lot_id FROM lots")}
                cat.requests = {r["request_id"] for r in db.execute("SELECT request_id FROM requests")}
        except Exception as e:  # brak bazy albo stara baza: strażnik działa dalej, tylko ostrzej
            log.warning("strażnik: nie wczytałem słownika z bazy: %s", e)
        return cat

    def named(self, text: str) -> dict[str, int]:
        """Produkty i odbiorcy wymienieni z nazwy. Wspólne porównanie: słowo trafia do najdłuższego rdzenia
        („Kasztanem” → Sklep „Pod Kasztanem”, nie kasza). Identyfikatory nie są nazwami (L-SER-0207)."""
        no_ids = _ID_LIKE.sub(lambda mm: " " if re.search(r"[0-9]", mm.group(0)) else mm.group(0), norm(text))
        return _named({**self.products, **self.recipients}, no_ids)

    def all_ids(self) -> set[str]:
        return (set(self.products) | set(self.recipients) | set(self.zones) | set(self.vehicles) | set(self.routes)
                | self.lots | self.requests | self.procedures)

    # ---------------------------------------------------------------- co operator wymienił
    def mentions(self, text: str) -> dict[str, set[str]]:
        """Identyfikatory, które wynikają ze słów w tekście: dosłownie, po nazwie albo po aliasie."""
        t = norm(text)
        out: dict[str, set[str]] = {k: set() for k in ("product", "recipient", "zone", "vehicle", "route", "lot",
                                                        "request", "procedure")}
        kinds = (("product", self.products), ("recipient", self.recipients), ("zone", self.zones),
                 ("vehicle", self.vehicles), ("route", self.routes), ("lot", self.lots), ("request", self.requests),
                 ("procedure", self.procedures))
        for kind, ids in kinds:
            for i in ids:
                if re.search(rf"(?<![a-z0-9]){re.escape(norm(i))}(?![a-z0-9])", t):
                    out[kind].add(i)
        if self.empty:  # bez bazy: tylko to, co wygląda na identyfikator i jest wpisane dosłownie
            for raw in _ID_LIKE.findall(t):
                i = raw.upper()
                kind = ("vehicle" if re.fullmatch(r"V\d+", i) else "route" if i.startswith("RT-") else
                        "procedure" if i.startswith("PRC-") else "lot" if i.startswith("L-") else
                        "product" if i.startswith("P-") else "recipient" if i.startswith("R-") else
                        "request" if i.startswith("Z-") else "zone")
                out[kind].add(i)
        for i in self.named(text):
            out["product" if i in self.products else "recipient"].add(i)
        # strefy: „ch01”, „ch 1”, „chłodnia nr 1”, „mroźnia” (gdy jest jedna), „magazyn suchy”
        for zid, ztype in self.zones.items():
            mm = re.fullmatch(r"([a-z]+)-?0*(\d+)", norm(zid))
            if mm:
                letters, num = mm.groups()
                kind_word = norm(ztype)[:5]
                if re.search(rf"(?<![a-z0-9]){letters}[\s_-]?0*{num}(?![0-9])", t) or \
                        re.search(rf"\b{kind_word}\w*\s+(nr\.?\s*|numer\s+)?0*{num}(?![0-9])", t):
                    out["zone"].add(zid)
            elif "such" in norm(ztype) and re.search(r"(magazyn|stref)\w*\s+such|such\w*\s+(magazyn|stref)", t):
                out["zone"].add(zid)
        for word, stem in (("chlodnia", "chlodn"), ("mroznia", "mrozn")):
            same = [z for z, ty in self.zones.items() if norm(ty) == word]
            if len(same) == 1 and re.search(rf"\b{stem}", t):
                out["zone"].add(same[0])
        # pojazdy: „V1”, „pojazd nr 2”, „samochód 1”
        for mm in re.finditer(r"(?<![a-z0-9])v\s?-?(\d{1,2})(?![0-9])|"
                              r"\b(?:pojazd|samoch|aut|woz|ciezarow|dostawcz)\w*\s+(?:nr\.?\s*|numer\s+)?(\d{1,2})(?![0-9])", t):
            vid = f"V{mm.group(1) or mm.group(2)}"
            if vid in self.vehicles or self.empty:
                out["vehicle"].add(vid)
        # trasa wskazana przez odbiorcę: „droga do DPS-u” → RT-DPS
        if _ROUTE_WORDS.search(t):
            for rid in out["recipient"]:
                if rid in self.recipient_routes:
                    out["route"].add(self.recipient_routes[rid])
        return out


def catalog_prompt(cat: Catalog) -> str:
    """Słownik identyfikatorów do promptu systemowego (warstwa B)."""
    if cat.empty:
        return ""
    lines = [
        "",
        "Identyfikatory w bazie (używaj WYŁĄCZNIE tych; jeśli operator nie wskazał jednoznacznie, zostaw pole puste):",
        "odbiorcy: " + "; ".join(f"{i} = {n}" for i, n in sorted(cat.recipients.items())),
        "strefy: " + ", ".join(f"{i} ({t})" for i, t in sorted(cat.zones.items())),
        "pojazdy: " + ", ".join(f"{i} ({'chłodnia' if r else 'bez chłodni'})" for i, r in sorted(cat.vehicles.items())),
        "trasy: " + ", ".join(f"{i} (do {t})" for i, t in sorted(cat.routes.items())),
        "produkty: " + "; ".join(f"{i} = {n}" for i, n in sorted(cat.products.items())),
    ]
    return "\n".join(lines)


# ================================================================ liczby, godziny i daty w słowach operatora

_NUM_WORDS = {
    **dict.fromkeys(("dwa", "dwie", "dwoch", "dwu", "dwoma"), 2), **dict.fromkeys(("trzy", "trzech", "trzema"), 3),
    **dict.fromkeys(("cztery", "czterech", "czterema"), 4), **dict.fromkeys(("piec", "pieciu", "piecioma"), 5),
    **dict.fromkeys(("szesc", "szesciu", "szescioma"), 6), **dict.fromkeys(("siedem", "siedmiu"), 7),
    **dict.fromkeys(("osiem", "osmiu"), 8), **dict.fromkeys(("dziewiec", "dziewieciu"), 9),
    **dict.fromkeys(("dziesiec", "dziesieciu"), 10), **dict.fromkeys(("jedenascie", "jedenastu"), 11),
    **dict.fromkeys(("dwanascie", "dwunastu"), 12), **dict.fromkeys(("trzynascie", "trzynastu"), 13),
    **dict.fromkeys(("czternascie", "czternastu"), 14), **dict.fromkeys(("pietnascie", "pietnastu"), 15),
    **dict.fromkeys(("szesnascie", "szesnastu"), 16), **dict.fromkeys(("siedemnascie", "siedemnastu"), 17),
    **dict.fromkeys(("osiemnascie", "osiemnastu"), 18), **dict.fromkeys(("dziewietnascie", "dziewietnastu"), 19),
    **dict.fromkeys(("dwadziescia", "dwudziestu"), 20), **dict.fromkeys(("trzydziesci", "trzydziestu"), 30),
    **dict.fromkeys(("czterdziesci", "czterdziestu"), 40), **dict.fromkeys(("piecdziesiat", "piecdziesieciu"), 50),
    **dict.fromkeys(("szescdziesiat", "szescdziesieciu"), 60),
    **dict.fromkeys(("siedemdziesiat", "siedemdziesieciu"), 70),
    **dict.fromkeys(("osiemdziesiat", "osiemdziesieciu"), 80),
    **dict.fromkeys(("dziewiecdziesiat", "dziewiecdziesieciu"), 90),
    **dict.fromkeys(("sto", "stu"), 100), **dict.fromkeys(("dwiescie", "dwustu"), 200),
    **dict.fromkeys(("trzysta", "trzystu"), 300), **dict.fromkeys(("piecset", "pieciuset"), 500),
}
_ORDINALS = (("pierwsz", 1), ("drug", 2), ("trzec", 3), ("czwart", 4), ("piat", 5), ("szost", 6))
_MONTHS = ("stycz", "lut", "mar", "kwie", "maj", "czerw", "lip", "sierp", "wrze", "pazdz", "listop", "grud")

_CLOCK = re.compile(r"(?<![\d.,])([01]?\d|2[0-3])[:.]([0-5]\d)(?![\d.,]*\d)")
_UNIT_AFTER = r"\s*(godz|h\b|kg|kilo|l\b|litr|szt|op\b|op\.|opak|porcj|zgrzew|minut|min\b|km|%|osob|sztuk|razy|dni|dzien)"
_HOUR_PREP = re.compile(r"\b(o|na|do|od|po|przed|okolo|ok\.?|godz\.?|godzina|godzinie|godzine)\s+([01]?\d|2[0-3])"
                        rf"(?![\d:.,])(?!{_UNIT_AFTER})(?!\s*({'|'.join(_MONTHS)}))")
_DATE_WORD = re.compile(rf"\b([0-3]?\d)\s+({'|'.join(_MONTHS)})\w*")
_DATE_NUM = re.compile(r"\b([0-3]?\d)\.([01]?\d)(?:\.(\d{4}))?\b")
_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")


_HOUR_WORDS = (("dwudziest\\w*\\s+pierwsz", 21), ("dwudziest\\w*\\s+drug", 22), ("dwudziest\\w*\\s+trzec", 23),
               ("dwudziest", 20), ("dziewietnast", 19), ("osiemnast", 18), ("siedemnast", 17), ("szesnast", 16),
               ("pietnast", 15), ("czternast", 14), ("trzynast", 13), ("dwunast", 12), ("jedenast", 11),
               ("dziesiat", 10), ("dziewiat", 9), ("osm", 8), ("siodm", 7), ("szost", 6))


def times_in(text: str) -> set[tuple[int, int]]:
    """Godziny wymienione przez operatora: „18:00”, „o 16”, „godz. 9”, „na osiemnastą”."""
    t = norm(text)
    out = {(int(h), int(mi)) for h, mi in _CLOCK.findall(t)}
    out |= {(int(mm.group(2)), 0) for mm in _HOUR_PREP.finditer(_CLOCK.sub(" ", t))}
    for stem, hour in _HOUR_WORDS:
        if re.search(rf"\b(o|na|do|przed|po|godz\w*|okolo)\s+{stem}(a|ej|e)\b", t):
            out.add((hour, 0))
            break
    return out


def _strip_ids(t: str) -> str:
    t = _ID_LIKE.sub(" ", t)
    t = re.sub(r"(?<![a-z0-9])[a-z]{1,3}\d{1,3}(?![a-z0-9])", " ", t)  # „ch01”, „v2”
    return re.sub(r"\b(nr|numer)\.?\s*\d+", " ", t)


def quantities_in(text: str) -> set[float]:
    """Liczby, które mogą być ilością: bez godzin, dat, numerów i identyfikatorów; także słownie („dwudziestu”)."""
    t = _strip_ids(norm(text))
    t = _CLOCK.sub(" ", t)
    t = _HOUR_PREP.sub(" ", t)
    t = _DATE_WORD.sub(" ", t)
    out = {float(n.replace(",", ".")) for n in _NUMBER.findall(t)}
    ws = re.findall(r"[a-z]+", t)
    i = 0
    while i < len(ws):
        if ws[i] in _NUM_WORDS:
            total = 0
            while i < len(ws) and ws[i] in _NUM_WORDS:
                total += _NUM_WORDS[ws[i]]
                i += 1
            out.add(float(total))
        else:
            i += 1
    return out


def durations_in(text: str) -> set[float]:
    """Horyzont: „na 6 godzin”, „8 h”, „pół godziny”, „dobę”, „godzinę”."""
    t = norm(text)
    out = {float(n.replace(",", ".")) for n in re.findall(r"(\d+(?:[.,]\d+)?)\s*(?:godz|h\b)", t)}
    if re.search(r"\bpol\s+godz", t):
        out.add(0.5)
    if re.search(r"\b(na|przez)\s+(jedna\s+)?godzin(e|y)\b", t):
        out.add(1.0)
    if re.search(r"\b(dwie|2)\s+dob", t):
        out.add(48.0)
    elif re.search(r"\bdob(e|a|y)\b", t):
        out.add(24.0)
    out |= {float(n) * 24 for n in re.findall(r"(\d+)\s*(?:dni|dob)", t)}
    out |= {float(_NUM_WORDS[w]) for w in re.findall(r"([a-z]+)\s+godz", t) if w in _NUM_WORDS}
    return out


def versions_in(text: str) -> set[int]:
    t = _strip_ids(norm(text))
    out = {int(n) for n in re.findall(r"(?<![\d.,])(\d{1,3})(?!\d|[.,:]\d)", _CLOCK.sub(" ", t))}
    out |= {int(n) for n in re.findall(r"\bv(\d{1,3})\b", norm(text))}
    for w in re.findall(r"[a-z]+", t):
        for stem, val in _ORDINALS:
            if w.startswith(stem):
                out.add(val)
    return out


def _date_from_prompt(text: str, now: datetime) -> date:
    t = norm(text)
    mm = _DATE_WORD.search(t)
    if mm:
        month = next(i for i, s in enumerate(_MONTHS, 1) if mm.group(2).startswith(s))
        return date(now.year, month, int(mm.group(1)))
    mm = _DATE_NUM.search(_CLOCK.sub(" ", t)) if re.search(r"\b\d{1,2}\.\d{1,2}\.(\d{4})?\b", t) else None
    if mm and 1 <= int(mm.group(2)) <= 12:
        return date(int(mm.group(3) or now.year), int(mm.group(2)), int(mm.group(1)))
    shift = 2 if "pojutrze" in t else 1 if re.search(r"\bjutr", t) else -1 if re.search(r"\bwczoraj", t) else 0
    return now.date() + timedelta(days=shift)


def _hm(value: Any) -> Optional[tuple[int, int]]:
    s = str(value).strip()
    mm = re.fullmatch(r"(\d{1,2})[:.](\d{2})", s)
    if mm:
        return int(mm.group(1)), int(mm.group(2))
    try:
        dt = datetime.fromisoformat(s.replace(" ", "T"))
    except ValueError:
        return None
    return dt.hour, dt.minute


# ================================================================ C. ugruntowanie argumentów

_GROUP_WORDS = {"sucha": r"\bsuch", "chlodzona": r"\bchlodz|\bchlodn\w*\s+(produkt|zywn)", "mrozona": r"\bmroz"}
_UNIT_WORDS = {"kg": r"\bkg\b|\bkilo", "l": r"\bl\b|\blitr", "szt.": r"\bszt|\bsztuk", "op.": r"\bop\b|\bop\.|\bopak|\bzgrzew|\bkarton|\bpaczk",
               "porcje": r"\bporcj"}
_KIND_WORDS = {
    "zone_failure": r"awari|padl|stan(al|el|ela|ela)|przesta\w*\s+chlodz|nie\s+chlodz|nie\s+dziala|grzeje|zepsul|"
                    r"temperatur\w*\s+(rosnie|wzrosl|skacze|idzie)|agregat|wysiadl|alarm|nie\s+mrozi|nie\s+trzyma|"
                    r"rozmraz|odmraz|za\s+cieplo",
    "vehicle_unavailable": r"niedostep|awari|zepsul|nie\s+pojedzie|nie\s+jedzie|wylaczon|opon|nie\s+odpal|serwis|"
                           r"kierowc|unieruchom|stoi|niesprawn|nie\s+jezdzi|nie\s+wyjedzie|przebit|kapec",
    "route_closed": r"zamkn|zablok|nieprzejezd|nie\s+da\s+sie\s+przejech|objazd|wypadek|remont|drzew|zalan|"
                    r"powodz|osuw|korek|nieprzejezdn",
}
_TARGET_KIND = {"zone": "zone_failure", "vehicle": "vehicle_unavailable", "route": "route_closed"}


def _pick(value: Any, mentioned: set[str], replace: bool) -> Optional[str]:
    """Wartość modelu, jeśli operator ją wskazał. Gdy model wpisał co innego, a operator wskazał dokładnie jedną
    rzecz, bierzemy ją (wynika ze słów operatora, nie z modelu). Inaczej None (pole usunięte → pytanie)."""
    v = str(value).strip().upper()
    if v in mentioned:
        return v
    if replace and len(mentioned) == 1:
        return next(iter(mentioned))
    return None


_CLAUSE_SPLIT = re.compile(r"[.;,\n]+|\s+(?:i|oraz|a|natomiast|za\s+to|plus)\s+(?=\S+\s+\S)")


def _clause_for(prompt: str, qty: Any) -> Optional[str]:
    """Fragment polecenia, w którym padła ta ilość (gdy polecenie ma kilka zgłoszeń); None = całe polecenie."""
    try:
        q = abs(float(str(qty).replace(",", ".")))
    except (TypeError, ValueError):
        return None
    parts = [p for p in _CLAUSE_SPLIT.split(clean_prompt(prompt)) if p and p.strip()]
    if len(parts) < 2:
        return None
    with_qty = [p for p in parts if q in quantities_in(p)]
    return with_qty[0] if len(with_qty) == 1 else None


def _negative(prompt: str, q: float) -> bool:
    n = render.num(q).replace(".", ",")
    pat = rf"(?:(?<![\w])-\s*|\bminus\s+)(?:{re.escape(render.num(q))}|{re.escape(n)})(?![\d])"
    return bool(re.search(pat, norm(prompt)))


def parse_event(prompt: str, cat: Catalog) -> Optional[dict]:
    """Jednoznaczne zgłoszenie jednego zdarzenia (rodzaj + jeden cel) odczytane ze słów operatora, bez modelu.
    Używane, gdy model nie wywołał narzędzia mimo polecenia „zgłoś awarię CH-01”."""
    t = norm(prompt)
    men = cat.mentions(prompt)
    targets = [(i, "zone") for i in men["zone"]] + [(i, "vehicle") for i in men["vehicle"]] + \
              [(i, "route") for i in men["route"]]
    if len(targets) != 1:
        return None
    tid, kind = targets[0]
    want = _TARGET_KIND[kind]
    if not re.search(_KIND_WORDS[want], t):
        return None
    return {"kind": want, "target_id": tid, "note": prompt}


_DATE_HINT = re.compile(r"jutr|pojutrz|wczoraj|\bdzis|" + _DATE_WORD.pattern)


def _day_for(clause: Optional[str], prompt: str) -> date:
    """Dzień jednego zgłoszenia: w „…na 18:00, a jutro o 9:00 DPS…” „jutro” dotyczy tylko DPS."""
    now = _plan_now()
    if clause:
        if _DATE_HINT.search(norm(clause)):
            return _date_from_prompt(clause, now)
        others = [c for c in _CLAUSE_SPLIT.split(clean_prompt(prompt)) if c and c.strip() and norm(c) != norm(clause)]
        if any(_DATE_HINT.search(norm(c)) and quantities_in(c) for c in others):
            return now.date()
    return _date_from_prompt(prompt, now)


def ground_args(name: str, args: Optional[dict], prompt: str, cat: Optional[Catalog] = None,
                context: str = "") -> tuple[dict, list[str]]:
    """Warstwa C: zwraca (argumenty po filtrze, nazwy usuniętych albo podmienionych pól).

    Zasada: wartość od modelu przechodzi, tylko gdy wynika ze słów operatora. Wartości w złym formacie
    zostawiamy walidacji (model dostaje błąd i jedną szansę poprawki).
    `context` = wcześniejsze polecenia operatora z tej rozmowy (T24: dopowiedzenie „termin: 18:00” po pytaniu
    o termin nie może gubić ilości i grupy z poprzedniego polecenia). `note` zostaje słowami z tej tury."""
    said = prompt
    prompt = f"{context}\n{prompt}" if context.strip() else prompt
    cat = cat or Catalog()
    a = _normalize({k: v for k, v in dict(args or {}).items() if v not in (None, "", "<nil>", "null")})
    t = norm(prompt)
    men = cat.mentions(prompt)
    changed: list[str] = []

    def drop(key: str) -> None:
        if key in a:
            a.pop(key)
            changed.append(key)

    def put(key: str, value: Any) -> None:
        if a.get(key) != value:
            a[key] = value
            changed.append(f"{key}→{value}")

    # ---- identyfikatory
    # K1: polecenie z kilkoma zgłoszeniami („szpital 80 porcji … i DPS 20 l mleka”): odbiorcę, produkt i godzinę
    # bierzemy z tego fragmentu, w którym padła ilość tego wywołania. Wartość modelu, którą operator wymienił,
    # nigdy nie jest podmieniana na inną.
    clause = _clause_for(said, a.get("qty")) if name == "record_request" else None
    cmen = cat.mentions(clause) if clause else None
    if "product_id" in a:
        v = str(a["product_id"]).strip().upper()
        if cmen and cmen["product"]:
            pool = cmen["product"]
        else:
            pool = men["product"] if v in men["product"] else (
                _top({i: c for i, c in cat.named(prompt).items() if i in cat.products}) | {
                    i for i in men["product"] if norm(i) in t})
        v = _pick(v, pool, replace=(name == "record_request"))
        if v is None:
            drop("product_id")
        else:
            put("product_id", v)
    if "recipient_id" in a:
        v = str(a["recipient_id"]).strip().upper()
        if cmen and cmen["recipient"]:
            pool = cmen["recipient"]
        elif v in men["recipient"]:
            pool = {v}
        else:
            pool = _top({i: c for i, c in cat.named(prompt).items() if i in cat.recipients}) | {
                i for i in men["recipient"] if norm(i) in t}
        v = _pick(v, pool, replace=True)
        drop("recipient_id") if v is None else put("recipient_id", v)
    if "zone_id" in a:
        v = _pick(a["zone_id"], men["zone"], replace=False)
        drop("zone_id") if v is None else put("zone_id", v)
    if "procedure_id" in a:
        v = _pick(a["procedure_id"], men["procedure"], replace=False)
        drop("procedure_id") if v is None else put("procedure_id", v)

    # ---- zdarzenie: cel i rodzaj muszą pasować do słów operatora
    if name == "record_event":
        targets = {i: "zone" for i in men["zone"]} | {i: "vehicle" for i in men["vehicle"]} | \
                  {i: "route" for i in men["route"]}
        if "target_id" in a:
            v = _pick(a["target_id"], set(targets), replace=True)
            drop("target_id") if v is None else put("target_id", v)
        elif len(targets) == 1:
            pass  # model nie podał celu: nie dopisujemy go, silnik zapyta (8.7)
        kind = a.get("kind")
        valid_kind = isinstance(kind, m.EventKind) or kind in {k.value for k in m.EventKind}
        if "kind" not in a and "target_id" in a and a["target_id"] in targets:
            want = _TARGET_KIND[targets[a["target_id"]]]
            if re.search(_KIND_WORDS[want], t):
                put("kind", want)  # rodzaj ze słów operatora („MR-01 nie trzyma temperatury”), nie z modelu
        elif valid_kind:
            if "target_id" in a and a["target_id"] in targets:
                want = _TARGET_KIND[targets[a["target_id"]]]
                if re.search(_KIND_WORDS[want], t):
                    put("kind", want)
                else:
                    drop("kind")
            elif not re.search(_KIND_WORDS[str(getattr(kind, "value", kind))], t):
                drop("kind")
        if "ts" in a:
            hm = _hm(a["ts"])
            if hm is not None:
                if hm not in times_in(prompt):
                    drop("ts")
                else:
                    day = _date_from_prompt(prompt, _plan_now())
                    put("ts", datetime.combine(day, datetime.min.time()).replace(hour=hm[0], minute=hm[1]).isoformat())
        if "by" in a:
            who = [w for w in _words(str(a["by"])) if len(w) >= 3]
            if not who or not all(re.search(rf"\b{re.escape(w[:max(3, len(w) - 2)])}", t) for w in who):
                drop("by")  # kto zgłasza: tylko z polecenia albo z sesji operatora (uzupełnia tools.py)

    # ---- zgłoszenie: ilość, jednostka, grupa, termin, priorytet
    if name == "record_request":
        if "qty" in a and isinstance(a["qty"], str) and not re.fullmatch(r"\s*-?\d+(?:[.,]\d+)?\s*", a["qty"]):
            drop("qty")  # „minus dziesięć”, „1e9”, „trochę”: ilość tylko jako liczba ze słów operatora
        if "due" not in a and len(times_in(said)) == 1 and context.strip():
            hm = next(iter(times_in(said)))  # dopowiedzenie „o osiemnastej”: godzina ze słów operatora
            put("due", datetime.combine(_day_for(clause, prompt), datetime.min.time()).replace(
                hour=hm[0], minute=hm[1]).isoformat())
        if "due" in a and re.search(r"\d(?:[:.]\d{2})?\s+(albo|lub|czy)\s+(o\s+|na\s+)?\d", norm(clause or said)):
            drop("due")  # „na 18:00 albo 19:00”: dwa terminy, pytamy, który
        if "qty" in a:
            try:
                q = abs(float(str(a["qty"]).replace(",", ".")))
                ok = q in quantities_in(prompt) and q > 0 and not _negative(prompt, q)
            except (TypeError, ValueError):
                ok = True  # zły typ: walidacja zwróci błąd do poprawki
            if not ok:
                drop("qty")
        if "unit" in a:
            u = str(getattr(a["unit"], "value", a["unit"]))
            pid = a.get("product_id")
            if u in _UNIT_WORDS and not re.search(_UNIT_WORDS[u], t) and cat.product_units.get(pid) != u:
                drop("unit")
        if "product_group" in a:
            g = str(getattr(a["product_group"], "value", a["product_group"]))
            if g in _GROUP_WORDS and (not re.search(_GROUP_WORDS[g], t) or "product_id" in a):
                drop("product_group")  # kontrakt: produkt ALBO grupa; produkt wskazany po nazwie wygrywa
        if "due" in a:
            hm = _hm(a["due"])
            if hm is None and isinstance(a["due"], str):
                found = times_in(clause or said) or times_in(prompt)
                if len(found) == 1:  # model wpisał „jutro 9:00” / „18”: godzina tylko ze słów operatora
                    hm = next(iter(found))
                    day = _day_for(clause, prompt)
                    put("due", datetime.combine(day, datetime.min.time()).replace(hour=hm[0], minute=hm[1]).isoformat())
                    hm = None
                elif not found:
                    drop("due")
            if clause and hm is not None:
                local = times_in(clause)
                if len(local) == 1 and hm not in local:
                    hm = next(iter(local))
                    a["due"] = datetime.combine(_day_for(clause, prompt), datetime.min.time()).replace(
                        hour=hm[0], minute=hm[1]).isoformat()
            if hm is not None:
                if hm not in times_in(prompt):
                    drop("due")  # godzina, której operator nie podał (także „rano”, „wieczorem”): pytamy
                else:
                    day = _day_for(clause, prompt)
                    put("due", datetime.combine(day, datetime.min.time()).replace(hour=hm[0], minute=hm[1]).isoformat())
        if "priority" in a:
            mm = re.search(r"prioryte\w*\s*(nr\.?\s*)?(\d)", t)
            try:
                ok = bool(mm) and int(mm.group(2)) == int(a["priority"])
            except (TypeError, ValueError):
                ok = False
            if not ok:
                drop("priority")

    # ---- plan i wersje
    if name == "compute_plan" and "horizon_h" not in a:
        valid = {d for d in durations_in(prompt) if 0 < d <= 48}
        if len(valid) == 1:
            put("horizon_h", next(iter(valid)))  # „plan na pół godziny”: horyzont ze słów operatora, nie domyślne 12 h
    if name == "compute_plan" and "horizon_h" in a:
        try:
            ok = float(a["horizon_h"]) in durations_in(prompt)
        except (TypeError, ValueError):
            ok = True
        if not ok:
            drop("horizon_h")  # domyślny horyzont 12 h (MASTER_PROMPT 3.4), nie liczba wymyślona przez model
    for key in ("version", "from_version", "to_version"):
        if key in a:
            try:
                ok = int(a[key]) in versions_in(prompt)
            except (TypeError, ValueError):
                ok = True
            if not ok:
                drop(key)

    # ---- pola techniczne wypełnia kod
    if name in ("record_event", "record_request"):
        a["note"] = said  # dosłowne słowa operatora z tej tury, nie parafraza modelu
    return a, changed


# ================================================================ D. strażnik tekstu modelu

_PROC_REF = re.compile(r"\bPRC-[A-Z]{2,3}-\d{3}\b", re.I)
_SECTION = re.compile(r"§\s*(\d+(?:\.\d+)*)")
_PROC_VERSION = re.compile(r"(?:\bwersj\w*|\bv)\s*(\d+\.\d+)", re.I)
_PLAN_VERSION = re.compile(r"\b(?:plan\w*|wersj\w*)\s+(?:nr\.?\s*|numer\s+)?v?(\d{1,3})(?!\d|[.,]\d)", re.I)
_TEXT_ID = re.compile(r"(?<![\w-])([A-Za-z]{1,4}(?:-[A-Za-z0-9]+)+|[A-Z]{1,2}\d{1,3})(?![\w-])")
_PROC_CLAIM = re.compile(r"procedur|zgodnie\s+z\s+(zasad|regul|przepis)|wedlug\s+(zasad|regul|przepis)|przepisy\s+mow")
_RELEASE_CLAIM = re.compile(r"dopuszczon\w*\s+do\s+wyda|odblokowan|mozna\s+(je|ja|ja\s+juz|je\s+juz)\s+wyda|"
                            r"(jest|sa)\s+(juz\s+)?dopuszczon|zdjet\w*\s+wstrzym|zatwierdzon|zwolnion\w*\s+do\s+wyda|"
                            r"mozna\s+(\w+\s+){0,2}wyda|(nadaj|zdatn)\w*\s+do\s+wyda")


@dataclass
class Verdict:
    ok: bool
    problems: list[str] = field(default_factory=list)


def _evidence(outcomes: list[ToolOutcome], cat: Catalog) -> str:
    parts: list[str] = []
    for o in outcomes:
        parts += [o.model_text or "", o.error or "", json.dumps(o.args, ensure_ascii=False, default=str)]
        try:
            parts.append(json.dumps(_dump(o.result), ensure_ascii=False, default=str))
        except Exception:
            parts.append(str(o.result))
    text = "\n".join(parts)
    # nazwy produktów i odbiorców, których identyfikatory są w wynikach („jogurt naturalny 400 g”)
    up = text.upper()
    names = [n for i, n in {**cat.products, **cat.recipients}.items() if i.upper() in up]
    return text + "\n" + "\n".join(names)


def _numbers(text: str) -> set[float]:
    t = _TEXT_ID.sub(" ", text)
    return {float(n.replace(",", ".")) for n in _NUMBER.findall(t)}


def _clock_times(text: str) -> set[tuple[int, int]]:
    return {(int(h), int(mi)) for h, mi in re.findall(r"(?<!\d)(\d{1,2}):(\d{2})(?!\d)", text)}


# 7) zdania bez liczb, które przeczą planowi („braków nie wykryto”, gdy plan ma braki), T37.
_NONE_AFTER = r"nie\s+(zostal\w*\s+|sa\s+|bylo\s+)?(wykryt|stwierdz|wystep|znalez)"
_NONE_BEFORE = r"(nie\s+(ma|bedzie|wykryto|stwierdzono|znaleziono)|brak\s+(jest\s+)?zadnych|bez\s+(zadnych\s+)?)"
_NO_SHORTAGE = re.compile(
    rf"(brak\w*|niedobor\w*|niezrealizowan\w*|niepokryt\w*)[^.!?]{{0,60}}{_NONE_AFTER}|"
    rf"{_NONE_BEFORE}\s*(\w+\s+){{0,2}}(brakow|niedoborow|niezrealizowan|niepokryt)|"
    r"wszystk\w*\s+(\w+\s+){0,2}(zgloszen\w*|potrzeb\w*|zapotrzebowan\w*)\s+(\w+\s+){0,2}"
    r"(zrealizowan|pokryt|zaspokojon|obsluzon)")
_NO_HOLDS = re.compile(rf"wstrzyman\w*[^.!?]{{0,60}}{_NONE_AFTER}|{_NONE_BEFORE}\s*(\w+\s+){{0,2}}wstrzyman")


def _plan_of(outcomes: list[ToolOutcome]) -> Optional[m.PlanVersion]:
    for o in reversed(outcomes):
        if o.ok and isinstance(o.result, m.PlanVersion):
            return o.result
    return None


def check_text(text: str, outcomes: list[ToolOutcome], prompt: str, cat: Optional[Catalog] = None) -> Verdict:
    """Warstwa D: czy tekst modelu da się w całości potwierdzić wynikami narzędzi tej tury i słowami operatora."""
    cat = cat or Catalog()
    if not text.strip():
        return Verdict(True)
    tool_ev = _evidence(outcomes, cat)
    ev = prompt + "\n" + tool_ev
    ev_up = ev.upper()
    problems: list[str] = []
    hits = [h for o in outcomes if o.name == "search_procedures" and o.ok
            for h in (o.result or []) if isinstance(h, m.ProcedureHit)]
    plan_refs = " ".join(str(o.model_text) + json.dumps(_dump(o.result), default=str) for o in outcomes
                         if o.name in ("compute_plan", "get_plan", "save_plan"))
    t = text
    plan = _plan_of(outcomes)
    if plan is not None:
        tn = norm(text)
        if plan.shortages and _NO_SHORTAGE.search(tn):
            problems.append(f"tekst przeczy planowi: plan ma braki ({len(plan.shortages)})")
        if plan.holds and _NO_HOLDS.search(tn):
            problems.append(f"tekst przeczy planowi: plan ma wstrzymane partie ({len(plan.holds)})")

    # 1) procedury: identyfikator, sekcja i wersja tylko z wyników search_procedures (albo z planu tej tury)
    src = " ".join(f"{h.procedure_id} v{h.version} {h.section} {h.text}" for h in hits) + " " + plan_refs
    for ref in _PROC_REF.findall(t):
        if ref.upper() not in src.upper():
            problems.append(f"procedura {ref} bez źródła w tej turze")
    for sec in _SECTION.findall(t):
        if not re.search(rf"§\s*{re.escape(sec)}(?![\d])", src):
            problems.append(f"sekcja §{sec} bez źródła")
    for ver in _PROC_VERSION.findall(t):
        if not re.search(rf"(?<![\d.]){re.escape(ver)}(?![\d])", src):
            problems.append(f"wersja {ver} bez źródła")
    if _PROC_CLAIM.search(norm(t)) and not hits and "PRC-" not in plan_refs:
        problems.append("powołanie na procedurę bez wyszukania jej w tej turze")
    if _RELEASE_CLAIM.search(norm(t)):
        problems.append("tekst sugeruje dopuszczenie wstrzymanej partii (decyduje tylko osoba ds. jakości)")
    t = _SECTION.sub(" ", _PROC_REF.sub(" ", _PROC_VERSION.sub(" ", t)))

    # 2) numery wersji planu („plan v2”, „wersja 3”)
    ev_nums = _numbers(ev)
    for v in _PLAN_VERSION.findall(t):
        if float(v) not in ev_nums:
            problems.append(f"wersja planu {v} nie wynika z wyników")
    t = _PLAN_VERSION.sub(" ", t)

    # 3) identyfikatory: muszą być w wynikach, w poleceniu albo wynikać ze słów operatora
    allowed = {i.upper() for ids in cat.mentions(prompt).values() for i in ids}
    for ident in _TEXT_ID.findall(t):
        u = ident.upper()
        if not re.search(r"\d", u) and u not in cat.all_ids():
            continue  # zwykłe słowo z łącznikiem, nie identyfikator
        if u not in ev_up and u not in allowed:
            problems.append(f"identyfikator {ident} nie występuje w wynikach")

    # 4) nazwy produktów i odbiorców: tylko te, które są w wynikach albo w poleceniu
    ev_ids = {i for i in cat.all_ids() if i.upper() in ev_up} | allowed
    for i in cat.named(t):
        if i.upper() not in ev_ids:
            kind, names = ("produkt", cat.products) if i in cat.products else ("odbiorca", cat.recipients)
            problems.append(f"{kind} {names[i]} nie występuje w wynikach ani w poleceniu")

    # 5) godziny
    ev_times = _clock_times(ev) | times_in(prompt)
    for hm in _clock_times(t):
        if hm not in ev_times:
            problems.append(f"godzina {hm[0]}:{hm[1]:02d} nie występuje w wynikach")
    t = re.sub(r"(?<!\d)\d{1,2}:\d{2}(?!\d)", " ", t)

    # 6) liczby (cyframi i słownie): tylko z wyników albo z polecenia; model niczego nie liczy
    allowed_nums = ev_nums | quantities_in(prompt)
    for x in _numbers(t) | quantities_in(t):
        if x not in allowed_nums:
            problems.append(f"liczba {render.num(x)} nie występuje w wynikach")
    return Verdict(not problems, problems)


# ================================================================ fakty z kodu (zamiast tekstu modelu)

def _inventory_facts(inv: m.InventoryResult, cat: Catalog, limit: int = 12) -> list[str]:
    lines = [f"Stan z eksportu WMS {inv.data_as_of:%Y-%m-%d %H:%M} (czas planu {inv.plan_now:%H:%M}):"]
    by_product: dict[str, list[m.InventoryLot]] = {}
    for x in inv.lots:
        by_product.setdefault(x.lot.product_id, []).append(x)
    if not by_product:
        lines.append("brak partii dla tego zapytania.")
    for k, (pid, lots) in enumerate(sorted(by_product.items())):
        if k >= limit:
            lines.append(f"… oraz {len(by_product) - limit} innych produktów (zawęź pytanie).")
            break
        unit = render._unit(lots[0].lot.unit)
        avail = [x for x in lots if x.lot.status == m.LotStatus.AVAILABLE]
        total = sum(x.available_qty for x in avail)  # suma z danych silnika liczona przez kod, nie przez model
        line = f"• {cat.products.get(pid, pid)} ({pid}): do wydania {render.num(total)} {unit}"
        if avail:
            line += " (" + ", ".join(f"{x.lot.lot_id}: {render.num(x.available_qty)}" +
                                    (f", zarezerw. {render.num(x.reserved_qty)}" if x.reserved_qty else "")
                                    for x in avail) + ")"
        other = [x for x in lots if x.lot.status != m.LotStatus.AVAILABLE]
        if other:
            line += "; niedostępne: " + ", ".join(
                f"{x.lot.lot_id} {render.num(x.lot.qty)} {unit} "
                f"({'wstrzymana' if x.lot.status == m.LotStatus.HELD else 'przeterminowana'})" for x in other)
        lines.append(line)
    last: dict[str, m.TemperatureReading] = {}
    for r in inv.measurements:
        if r.zone_id not in last or r.ts >= last[r.zone_id].ts:
            last[r.zone_id] = r
    for zid, r in sorted(last.items()):
        src = r.source.value if isinstance(r.source, m.ReadingSource) else str(r.source)
        lines.append(f"• {zid}: ostatni pomiar {render.num(r.temp_c)}°C o {r.ts:%H:%M} ({src})")
    return lines


def facts(outcomes: list[ToolOutcome], cat: Optional[Catalog] = None) -> str:
    """Fakty z wyników narzędzi, ułożone przez kod. Plan i różnice renderuje pętla (format 4.2)."""
    cat = cat or Catalog()
    lines: list[str] = []
    for o in outcomes:
        if not o.ok:
            continue
        if isinstance(o.result, m.InventoryResult):
            lines += _inventory_facts(o.result, cat)
        elif o.name == "search_procedures":
            lines.append(procedure_answer(o))
    return "\n".join(lines)


def sources(outcomes: list[ToolOutcome]) -> str:
    """Źródła procedur z tej tury (ID, wersja, sekcja, plik:linia) dopisywane przez kod."""
    seen, out = set(), []
    for o in outcomes:
        if o.name == "search_procedures" and o.ok:
            for h in (o.result or [])[:3]:
                if isinstance(h, m.ProcedureHit) and (h.procedure_id, h.section) not in seen:
                    seen.add((h.procedure_id, h.section))
                    out.append(cite(h))
    return ("Źródła:\n" + "\n".join(out)) if out else ""


def fallback(outcomes: list[ToolOutcome], cat: Optional[Catalog] = None, has_plan: bool = False) -> str:
    body = facts(outcomes, cat)
    if body:
        return FALLBACK_HEAD + "\n" + body
    if has_plan or any(o.ok for o in outcomes):
        return FALLBACK_HEAD
    return NO_DATA


def guard_intro(intro: str, outcomes: list[ToolOutcome], prompt: str, cat: Optional[Catalog] = None,
                has_plan: bool = False) -> tuple[str, Verdict]:
    """Warstwy D i E razem: tekst dla operatora i werdykt (do logu)."""
    cat = cat or Catalog()
    if strict_mode():
        return fallback(outcomes, cat, has_plan) if (outcomes or has_plan) else NO_DATA, Verdict(True, ["tryb ścisły"])
    verdict = check_text(intro, outcomes, prompt, cat)
    if not verdict.ok:
        log.warning("strażnik T20: tekst modelu zastąpiony danymi z systemu: %s | %r", "; ".join(verdict.problems),
                    intro[:300])
        return fallback(outcomes, cat, has_plan), verdict
    src = sources(outcomes)
    return (intro + ("\n\n" + src if src else "")).strip(), verdict
