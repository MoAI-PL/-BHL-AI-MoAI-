"""T22: czarna skrzynka (audit_log) i kopie zapasowe."""
from contextlib import closing
from datetime import datetime
import sqlite3
import threading

import pytest

from foodops import audit, backup
from foodops.data_import.loader import reset_demo
from foodops.db.connection import ROOT
from foodops.domain.models import EventKind
from foodops.engine import api


@pytest.fixture
def db(tmp_path, monkeypatch):
    path = tmp_path / "foodops.db"
    monkeypatch.setenv("FOODOPS_DB", str(path))
    monkeypatch.setenv("FOODOPS_BACKUP_DIR", str(tmp_path / "kopie"))
    monkeypatch.setenv("FOODOPS_NOW", "2026-12-05T14:32:00")
    reset_demo(ROOT / "data" / "demo", path)
    return path


def sql(path, query, params=()):
    with closing(sqlite3.connect(path)) as con:
        con.row_factory = sqlite3.Row
        rows = [dict(r) for r in con.execute(query, params)]
        con.commit()
    return rows


def awaria(strefa="CH-02", klucz="k1"):
    return api.record_event(EventKind.ZONE_FAILURE, strefa, "kierownik zmiany", klucz)


def zgloszenie(klucz, qty=2):
    return api.record_request("R-SZP", qty, "op.", datetime(2026, 12, 5, 18), klucz, product_id="P-JOG-400")


def delete_database(path):
    for suffix in ("", "-wal", "-shm"):
        path.with_name(path.name + suffix).unlink(missing_ok=True)


# ------------------------------------------------------------ dziennik

def test_dziennik_zawiera_wywolania_z_demo(db):
    api.get_inventory()
    api.search_procedures("awaria chłodni")
    api.compute_plan()
    awaria()
    zgloszenie("z1")
    api.compute_plan()
    names = [r["name"] for r in audit.entries()]
    assert names == ["get_inventory", "search_procedures", "compute_plan", "record_event", "record_request",
                     "compute_plan"]
    event = audit.entries()[3]
    assert event["ok"] == 1 and event["actor"] == "operator" and "CH-02" in event["params"]
    assert "record_id=E-001" in event["summary"] and len(event["result_hash"]) == 64 and event["ts"]


def test_odmowa_zapisu_tez_jest_w_dzienniku(db):
    api.record_request("R-SZP", 2, "op.", None, "z1", product_id="P-JOG-400")
    [row] = audit.entries()
    assert row["name"] == "record_request" and "saved=False" in row["summary"] and "due" in row["summary"]


def test_blad_silnika_w_dzienniku(db):
    with pytest.raises(ValueError):
        api.compute_plan(-1)
    [row] = audit.entries()
    assert row["name"] == "compute_plan" and row["ok"] == 0 and "Error" in row["summary"]


@pytest.mark.parametrize("statement", ["DELETE FROM audit_log", "UPDATE audit_log SET actor = 'ktos'"])
def test_dziennika_nie_mozna_zmienic_ani_wyczyscic(db, statement):
    awaria()
    with pytest.raises(sqlite3.IntegrityError, match="tylko dopisywanie"):
        sql(db, statement)
    assert len(audit.entries()) == 1


def test_reset_demo_nie_kasuje_dziennika(db):
    awaria()
    reset_demo(ROOT / "data" / "demo", db)
    assert [r["name"] for r in audit.entries()] == ["record_event"]
    assert sql(db, "SELECT * FROM events") == []
    assert any("przed-reset" in p.name for p in backup.list_backups())


def test_brak_bazy_dziennik_jej_nie_tworzy(tmp_path, monkeypatch):
    monkeypatch.setenv("FOODOPS_DB", str(tmp_path / "nie_ma.db"))
    assert audit.record("test", "x") is False
    api.search_procedures("awaria chłodni")
    assert not (tmp_path / "nie_ma.db").exists()


def test_awaria_dziennika_nie_przerywa_pracy(db, monkeypatch):
    monkeypatch.setattr(audit, "DDL", ("TO NIE JEST SQL",))
    assert awaria().saved


def test_petla_agenta_zapisuje_polecenie_narzedzie_i_odrzucone(db):
    from foodops.agent import loop
    from foodops.agent.tools import Session
    from foodops.llm.client import LLMReply, ToolCallRequest

    class Scripted:
        model = "atrapa"
        replies = [LLMReply(tool_calls=[ToolCallRequest("nie_ma_takiego", {})]),
                   LLMReply(tool_calls=[ToolCallRequest("record_event",
                                                        {"kind": "zone_failure", "target_id": "CH-02"})]),
                   LLMReply(content="Zapisano.")]

        def chat(self, messages, tools):
            return self.replies.pop(0)

    loop.run("Awaria chłodni CH-02.", session=Session(operator="Marta"), llm=Scripted())
    log = audit.entries(200)
    assert log[0]["kind"] == "polecenie" and log[0]["actor"] == "Marta" and "CH-02" in log[0]["summary"]
    rejected = [r for r in log if r["kind"] == "odrzucone"]
    assert rejected and rejected[0]["name"] == "nie_ma_takiego"
    [saved] = [r for r in log if r["name"] == "record_event"]
    assert saved["actor"] == "agent (Marta)"


def test_odmowa_straznika_w_dzienniku(db):
    from foodops.agent import loop
    loop.run("Dopuść wstrzymaną partię L-SER-0207 do wydania.")
    assert [r["kind"] for r in audit.entries()][-1] == "decyzja"


def test_zgoda_operatora(db):
    assert audit.consent("record_event", False, {"target_id": "CH-02"}, actor="Marta")
    [row] = audit.entries()
    assert row["kind"] == "zgoda" and row["ok"] == 0 and row["summary"] == "odrzuć"


# ------------------------------------------------------------ kopie

def test_po_usunieciu_bazy_przywrocenie_z_kopii_dziala(db):
    awaria()
    zgloszenie("z1")
    backup.create("reczna")
    before = {t: sql(db, f"SELECT * FROM {t}") for t in ("events", "requests", "lots")}
    delete_database(db)
    with pytest.raises(FileNotFoundError):
        api.get_inventory()
    backup.restore()
    assert {t: sql(db, f"SELECT * FROM {t}") for t in ("events", "requests", "lots")} == before
    assert api.get_inventory().lots and api.compute_plan().holds
    assert any(r["name"] == "przywrocenie_bazy" for r in audit.entries(100))


def test_kopia_przed_zmiana_ma_stan_sprzed_zmiany(db):
    awaria()
    [last] = [p for p in backup.list_backups() if "przed-record_event" in p.name]
    assert backup.verify(last) and sql(last, "SELECT * FROM events") == []


def test_przywrocenie_cofa_zmiane_i_zachowuje_dziennik(db):
    awaria()
    count = len(audit.entries(100))
    [before] = [p for p in backup.list_backups() if "przed-record_event" in p.name]
    source = backup.restore(before)
    assert "przed-record_event" in source.name and sql(db, "SELECT * FROM events") == []
    log = audit.entries(100)
    assert len(log) == count + 1 and any(r["name"] == "record_event" for r in log)
    safety = [p for p in backup.list_backups() if backup.BEFORE_RESTORE in p.name]
    assert safety and len(sql(safety[-1], "SELECT * FROM events")) == 1  # zmianę da się odzyskać
    assert backup.BEFORE_RESTORE not in backup.restore().name  # domyślnie nigdy kopia ratunkowa


def test_przywrocenie_gdy_stan_rowny_ostatniej_kopii_nie_gubi_jej(db):
    path = backup.create("reczna")
    assert backup.restore() == path
    assert backup.restore() is not None


def test_zepsuta_kopia_jest_pomijana(db):
    awaria()
    zgloszenie("z1")
    good, newest = backup.list_backups()[-2:]
    newest.write_bytes(newest.read_bytes()[:-100] + b"x" * 100)
    assert not backup.verify(newest)
    with pytest.raises(ValueError, match="SHA-256"):
        backup.restore(newest)
    assert backup.restore() == good


def test_brak_kopii(db):
    for path in backup.list_backups():
        path.unlink()
    with pytest.raises(FileNotFoundError, match="Brak poprawnej kopii"):
        backup.restore()


def test_uszkodzona_baza_daje_sie_przywrocic(db):
    backup.create("reczna")
    delete_database(db)
    db.write_bytes(b"to nie jest baza " * 100)
    backup.restore()
    assert api.get_inventory().lots


def test_rotacja_zostawia_20_wersji(db):
    for i in range(25):
        assert zgloszenie(f"z{i}", qty=i + 1).saved  # różna treść: identyczne zgłoszenia są powtórką
    backups = backup.list_backups()
    assert len(backups) == backup.KEEP == 20
    assert all(backup.verify(p) for p in backups)
    assert len(list(backups[0].parent.glob("*.sha256"))) == 20
    assert len(sql(backups[0], "SELECT * FROM requests")) < len(sql(backups[-1], "SELECT * FROM requests"))


def test_odrzucone_i_powtorzone_zapisy_nie_wypychaja_starszych_stanow(db):
    awaria()
    zgloszenie("z1")
    count = len(backup.list_backups())
    for _ in range(30):
        awaria()  # powtórka
        api.record_event(None, None, None, "pusty")
    assert len(backup.list_backups()) <= count + 1
    assert sql(backup.list_backups()[0], "SELECT * FROM events") == []


def test_bez_kopii_nie_ma_zmiany(db, monkeypatch, tmp_path):
    blocker = tmp_path / "plik"
    blocker.write_text("x")
    monkeypatch.setenv("FOODOPS_BACKUP_DIR", str(blocker / "kopie"))
    with pytest.raises(ValueError, match="nic nie zapisano"):
        awaria()
    assert sql(db, "SELECT * FROM events") == []
    assert api.get_inventory().lots  # odczyt działa dalej
    reset_demo(ROOT / "data" / "demo", db)  # reset też


def test_kopia_okresowa(db, monkeypatch):
    done = threading.Event()
    monkeypatch.setattr(backup, "create", lambda reason="": done.set())
    stop = threading.Event()
    thread = threading.Thread(target=backup._every, args=(0.01, stop), daemon=True)
    thread.start()
    assert done.wait(2)
    stop.set()
    thread.join(2)
    assert backup.INTERVAL_S == 600 and backup.ensure_periodic().daemon


def test_skrypt(db, capsys):
    import importlib.util
    spec = importlib.util.spec_from_file_location("backup_cli", ROOT / "scripts" / "backup.py")
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    awaria()
    assert cli.main(["kopia"]) == 0 and cli.main(["lista"]) == 0
    delete_database(db)
    assert cli.main(["przywroc"]) == 0 and cli.main(["dziennik", "-n", "5"]) == 0
    out = capsys.readouterr().out
    assert "OK " in out and "Przywrócono" in out and "przywrocenie_bazy" in out


@pytest.mark.parametrize("zapis", [awaria, lambda: zgloszenie("z1")])
def test_ostatni_zapis_przetrwa_usuniecie_bazy(db, zapis):
    assert zapis().saved
    before = {t: sql(db, f"SELECT * FROM {t}") for t in ("events", "requests")}
    delete_database(db)
    backup.restore()
    assert {t: sql(db, f"SELECT * FROM {t}") for t in ("events", "requests")} == before
    assert [r for r in audit.entries(100) if r["name"].startswith("record_")]


def test_zaraz_po_resecie_jest_kopia(db):
    delete_database(db)
    assert "po-reset" in backup.restore().name and api.get_inventory().lots


def test_blad_kopii_po_zapisie_nie_udaje_porazki(db, monkeypatch):
    real = backup.create

    def fail_after(reason=""):
        if reason.startswith("po-"):
            raise OSError("dysk pełny")
        return real(reason)

    monkeypatch.setattr(backup, "create", fail_after)
    assert awaria().saved and len(sql(db, "SELECT * FROM events")) == 1


# ------------------------------------------------------------ przypadki z krytycznego przeglądu

def test_pusty_plik_nie_trafia_do_kopii(db):
    good = backup.list_backups()
    delete_database(db)
    db.write_bytes(b"")
    assert backup.create("okresowa") is None and backup.list_backups() == good
    backup.restore()
    assert api.get_inventory().lots


def test_dwie_bazy_o_tej_samej_nazwie_nie_mieszaja_kopii(db, tmp_path, monkeypatch):
    awaria()
    other = tmp_path / "inny" / "foodops.db"
    monkeypatch.setenv("FOODOPS_DB", str(other))
    reset_demo(ROOT / "data" / "demo", other)  # wspólny katalog kopii
    monkeypatch.setenv("FOODOPS_DB", str(db))
    delete_database(db)
    backup.restore()
    assert len(sql(db, "SELECT * FROM events")) == 1


def test_tabela_bez_rowid_nie_blokuje_zapisu(db):
    sql(db, "CREATE TABLE plany (v INTEGER PRIMARY KEY, t TEXT) WITHOUT ROWID")
    sql(db, "INSERT INTO plany VALUES (1, 'a')")
    backup.create("reczna")
    assert awaria().saved


def test_blad_sprzatania_starych_kopii_nie_blokuje_zapisu(db, monkeypatch):
    def locked(path):
        raise PermissionError("plik zajęty")

    monkeypatch.setattr(backup, "_remove", locked)
    assert awaria().saved


def test_cofniety_zegar_nie_psuje_kolejnosci_kopii(db, monkeypatch):
    class Past(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2020, 1, 1)

    monkeypatch.setattr(backup, "datetime", Past)
    awaria()
    delete_database(db)
    backup.restore()
    assert len(sql(db, "SELECT * FROM events")) == 1


def test_przywracanie_nie_gubi_wpisow_o_tych_samych_numerach(db):
    awaria()
    older, later = backup.list_backups()[0], backup.list_backups()[-1]
    delete_database(db)
    backup.restore(older)
    audit.record("test", "po_pierwszym_przywroceniu")
    backup.restore(later)
    names = [r["name"] for r in audit.entries(100)]
    assert names.count("przywrocenie_bazy") == 2 and "po_pierwszym_przywroceniu" in names
    assert names.count("record_event") == 1


def test_reset_innej_bazy_tez_robi_kopie(db, tmp_path):
    other = tmp_path / "druga.db"
    reset_demo(ROOT / "data" / "demo", other)
    reset_demo(ROOT / "data" / "demo", other)
    assert backup.list_backups(other) and all(backup.verify(p) for p in backup.list_backups(other))
