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
