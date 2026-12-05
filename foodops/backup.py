"""Kopie zapasowe bazy (T22): przed każdą zmianą stanu, po niej i co 10 minut, 20 wersji, sumy SHA-256.

Kopię robi SQLite (`Connection.backup`, to samo co `sqlite3 .backup`), więc jest spójna także
w trybie WAL. Obok każdej kopii leży plik `.sha256`; przywracamy tylko kopie z poprawną sumą.

Wersja = inny stan magazynu. Jeśli od ostatniej kopii zmienił się tylko dziennik (`audit_log`),
nowa kopia zastępuje poprzednią, żeby odrzucone i powtórzone zapisy nie wypchnęły starszych stanów.
"""
from __future__ import annotations

from contextlib import closing
from datetime import datetime
import hashlib
import logging
import os
from pathlib import Path
import sqlite3
import threading
from typing import Optional

from foodops.db.connection import ROOT, connect, database_path, setting

log = logging.getLogger(__name__)

KEEP = 20
INTERVAL_S = 600
BEFORE_RESTORE = "przed-przywroceniem"

_lock = threading.RLock()
_periodic: Optional[threading.Thread] = None


def backup_dir() -> Path:
    return ROOT / (setting("FOODOPS_BACKUP_DIR", "var/backups") or "var/backups")


def _checksum_file(path: Path) -> Path:
    return path.with_name(path.name + ".sha256")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _prefix(database: Path) -> str:
    """Nazwa bazy i skrót jej ścieżki: dwie bazy „foodops.db” nie mogą mieszać swoich kopii."""
    return f"{database.stem}-{hashlib.sha256(str(database.resolve()).casefold().encode()).hexdigest()[:8]}"


def list_backups(database: Optional[Path] = None) -> list[Path]:
    """Kopie tej bazy od najstarszej do najnowszej. Kolejność wyznacza numer w nazwie, nie zegar,
    bo zegar laptopa bez sieci można cofnąć."""
    database = database or database_path()
    return sorted(backup_dir().glob(f"{_prefix(database)}--*.db"))


def _next_number(database: Path) -> int:
    numbers = [path.name.split("--")[1] for path in list_backups(database)]
    return max((int(n) for n in numbers if n.isdigit()), default=0) + 1


def _has_export(path: Path) -> bool:
    """Czy to baza magazynu z wczytanym eksportem, a nie pusty albo obcy plik."""
    with connect(path) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='export_meta'").fetchone():
            return False
        return db.execute("SELECT 1 FROM export_meta").fetchone() is not None


def verify(path: Path) -> bool:
    """Czy kopia istnieje, zgadza się z sumą SHA-256, przechodzi kontrolę SQLite i zawiera eksport magazynu."""
    try:
        expected = _checksum_file(path).read_text(encoding="utf-8").split()[0]
        if _sha256(path) != expected:
            return False
        return _intact(path) and _has_export(path)
    except (OSError, IndexError, UnicodeError, sqlite3.Error):
        return False


def _intact(path: Path) -> bool:
    with connect(path) as db:
        return db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def _state(path: Path) -> str:
    """Skrót stanu magazynu: wszystkie tabele poza dziennikiem."""
    digest = hashlib.sha256()
    with connect(path) as db:
        tables = [row[0] for row in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' "
            "AND name != 'audit_log' ORDER BY name")]
        for table in tables:
            digest.update(table.encode())
            # Sortujemy w Pythonie: nie każda tabela ma rowid (WITHOUT ROWID).
            for row in sorted(repr(tuple(row)) for row in db.execute(f'SELECT * FROM "{table}"')):
                digest.update(row.encode())
    return digest.hexdigest()


def _remove(path: Path) -> None:
    path.unlink(missing_ok=True)
    _checksum_file(path).unlink(missing_ok=True)


def _copy(source: Path, target: Path) -> None:
    with closing(sqlite3.connect(f"{source.resolve().as_uri()}?mode=ro", uri=True)) as src:
        with closing(sqlite3.connect(target)) as dst:
            src.execute("PRAGMA busy_timeout = 5000")
            src.backup(dst)
            dst.execute("PRAGMA journal_mode = DELETE")  # kopia to jeden plik, bez -wal obok


def create(reason: str = "reczna", database: Optional[Path] = None) -> Optional[Path]:
    """Robi kopię bazy (domyślnie skonfigurowanej). None, gdy nie ma bazy z eksportem: pusty plik
    po awarii nie może trafić do kopii i wypchnąć z nich dobrych stanów."""
    database = database or database_path()
    with _lock:
        if not database.is_file() or not _has_export(database):
            return None
        directory = backup_dir()
        directory.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        target = directory / f"{_prefix(database)}--{_next_number(database):06d}--{stamp}--{reason}.db"
        partial = target.with_suffix(".tmp")
        try:
            _copy(database, partial)
            if not _intact(partial):
                raise sqlite3.DatabaseError("kopia nie przeszła kontroli spójności (uszkodzona baza?)")
            os.replace(partial, target)
            _checksum_file(target).write_text(f"{_sha256(target)}  {target.name}\n", encoding="utf-8")
        except (OSError, sqlite3.Error):
            partial.unlink(missing_ok=True)
            _remove(target)
            raise
        try:
            _rotate(database, target)
        except (OSError, sqlite3.Error) as error:  # kopia już jest; sprzątanie nie może blokować zapisu
            log.warning("nie udało się posprzątać starych kopii: %s", error)
        log.info("kopia bazy: %s", target.name)
        return target


def _rotate(database: Path, newest: Path) -> None:
    older = [p for p in list_backups(database) if p != newest]
    # Kopii „przed przywróceniem” nie wybieramy domyślnie, więc nie może ona zastąpić zwykłej kopii.
    if (older and BEFORE_RESTORE not in newest.name and BEFORE_RESTORE not in older[-1].name
            and verify(older[-1]) and _state(older[-1]) == _state(newest)):
        _remove(older.pop())
    for path in older[:max(0, len(older) - (KEEP - 1))]:
        _remove(path)


def before_change(operation: str) -> None:
    """Kopia przed zmianą stanu. Gdy nie da się jej zrobić, zmiany nie wykonujemy."""
    try:
        create(f"przed-{operation}")
    except (OSError, sqlite3.Error) as error:
        raise ValueError(f"Nie udało się zrobić kopii bazy przed zmianą, nic nie zapisano: {error}") from error


def after_change(operation: str) -> None:
    """Kopia po udanej zmianie, żeby po utracie bazy nie przepadł ostatni zapis. Zmiana już jest zapisana,
    więc błąd kopii to tylko ostrzeżenie."""
    try:
        create(f"po-{operation}")
    except (OSError, sqlite3.Error) as error:
        log.warning("nie udało się zrobić kopii po zmianie (%s): %s", operation, error)


def restore(path: Optional[Path] = None) -> Path:
    """Przywraca bazę z podanej albo najnowszej poprawnej kopii.

    Obecną bazę (jeśli jest i da się ją odczytać) najpierw kopiuje, a nowsze wpisy dziennika przenosi
    do przywróconej, żeby czarna skrzynka nie traciła historii.
    """
    database = database_path()
    with _lock:
        if path is None:
            source = next((p for p in reversed(list_backups(database))
                           if BEFORE_RESTORE not in p.name and verify(p)), None)
            if source is None:
                raise FileNotFoundError(f"Brak poprawnej kopii bazy w {backup_dir()}.")
        else:
            source = Path(path)
            if not verify(source):
                raise ValueError(f"Kopia {source} nie istnieje albo ma złą sumę SHA-256; nie przywracam.")
        database.parent.mkdir(parents=True, exist_ok=True)
        partial = database.with_name(database.name + ".przywracanie")
        partial.unlink(missing_ok=True)
        _copy(source, partial)
        if database.is_file():
            try:
                _carry_over_log(database, partial)
                create(BEFORE_RESTORE)
            except (OSError, sqlite3.Error) as error:
                log.warning("przywracanie: obecnej bazy nie dało się odczytać: %s", error)
        try:
            for suffix in ("-wal", "-shm"):  # stary dziennik WAL zepsułby przywróconą bazę
                database.with_name(database.name + suffix).unlink(missing_ok=True)
            os.replace(partial, database)
        except OSError as error:
            partial.unlink(missing_ok=True)
            raise OSError(f"Nie można podmienić bazy {database}. Zamknij agenta i CLI, potem spróbuj ponownie. "
                          f"({error})") from error
    from foodops import audit

    audit.record("decyzja", "przywrocenie_bazy", {"kopia": source.name}, summary=f"przywrócono z {source.name}")
    return source


def _carry_over_log(current: Path, restored: Path) -> None:
    from foodops import audit

    with closing(sqlite3.connect(f"{current.resolve().as_uri()}?mode=ro", uri=True)) as src:
        if not src.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='audit_log'").fetchone():
            return
        rows = src.execute("SELECT id, ts, actor, kind, name, params, ok, summary, result_hash FROM audit_log "
                           "ORDER BY id").fetchall()
    with closing(sqlite3.connect(restored)) as dst, dst:
        for statement in audit.DDL:
            dst.execute(statement)
        # Porównujemy treść, nie numery: po wcześniejszym przywróceniu te same numery mogą oznaczać inne wpisy.
        columns = "ts, actor, kind, name, params, ok, summary, result_hash"
        known = set(dst.execute(f"SELECT {columns} FROM audit_log").fetchall())
        dst.executemany(f"INSERT INTO audit_log ({columns}) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        [row[1:] for row in rows if row[1:] not in known])


def ensure_periodic(interval_s: float = INTERVAL_S) -> threading.Thread:
    """Wątek robiący kopię co 10 minut, jeden na proces; kończy się razem z procesem."""
    global _periodic
    with _lock:
        if _periodic is None or not _periodic.is_alive():
            _periodic = threading.Thread(target=_every, args=(interval_s, threading.Event()),
                                         name="foodops-kopie", daemon=True)
            _periodic.start()
        return _periodic


def _every(interval_s: float, stop: threading.Event) -> None:
    while not stop.wait(interval_s):
        try:
            create("okresowa")
        except Exception as error:  # następna próba za kolejny okres
            log.warning("kopia okresowa nieudana: %s", error)
