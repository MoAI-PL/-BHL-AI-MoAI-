import pytest


@pytest.fixture(autouse=True)
def _poza_prawdziwa_baza(tmp_path_factory, monkeypatch):
    """Testy nie piszą dziennika ani kopii (T22) do prawdziwej bazy w `var/`.

    Testy, które potrzebują bazy, ustawiają własne FOODOPS_DB i to ono wtedy obowiązuje.
    """
    directory = tmp_path_factory.mktemp("foodops")
    monkeypatch.setenv("FOODOPS_DB", str(directory / "brak.db"))
    monkeypatch.setenv("FOODOPS_BACKUP_DIR", str(directory / "backups"))
    monkeypatch.setenv("FOODOPS_REPORT_DIR", str(directory / "reports"))
    # Domyślnie agent działa w trybie ścisłym (tekst z kodu). Starsze testy sprawdzają warstwę D strażnika
    # na tekście modelu, więc uruchamiamy je w trybie nieścisłym; tryb ścisły ma własne testy.
    monkeypatch.setenv("FOODOPS_STRICT", "0")
    # Pokaz na żywo może przesunąć scenariusz w .env (FOODOPS_NOW, FOODOPS_DEMO_SHIFT_H); testy liczą na 5.12, 14:32.
    monkeypatch.setenv("FOODOPS_DEMO_SHIFT_H", "0")
    monkeypatch.setenv("FOODOPS_NOW", "2026-12-05T14:32:00")
