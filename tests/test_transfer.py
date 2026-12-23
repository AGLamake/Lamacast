import time
from pathlib import Path

import pytest

from lamacast.connections import (
    Connection,
    ConnectionStore,
    ExpiredError,
    Kind,
    TransferError,
    export_connection,
    import_connection,
)
from lamacast.connections import transfer as transfer_module
from tests.test_connections import MemoryKeychain

SECRET = "rcon-pass-7f3a"
PASSWORD = "correct horse"
MAIN = Connection("Main", Kind.RCON, "10.0.0.5:7779", SECRET)

# Made once with the real parameters: lines people have sent must open in every later version.
FROM_ANOTHER_COMPUTER = (
    "lcx1.nmECfPyZwP_KLpzb3Qrhybm4Ce1q-XoXL6Zu3j9T42Dgr3qvOJ3ruKZTR7TQVPp-BCJt4DPM8Crx18xAyhk8"
    "V2hq46XYBXlptPykYSReB4uXW2DYCCv1G9vieleGlcJm1Mpi6ujaYsGuPhKzi0bMMNNd2nDam_Y2yqzw9GyUBgnE"
    "g1cwmv1e8OdV7iSxWQBaYfKKfsM"
)


@pytest.fixture
def quick_scrypt(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(transfer_module, "SCRYPT", {"n": 2**10, "r": 8, "p": 1})


def test_an_export_from_another_computer_opens_with_the_password() -> None:
    opened = import_connection(FROM_ANOTHER_COMPUTER, PASSWORD)
    assert (opened.name, opened.kind, opened.address) == (MAIN.name, MAIN.kind, MAIN.address)
    assert opened.secret == SECRET
    assert opened.imported
    assert opened.expires is None


@pytest.mark.usefixtures("quick_scrypt")
class TestTransfer:
    def test_the_text_shows_nothing_and_is_new_each_time(self) -> None:
        first, second = export_connection(MAIN, PASSWORD), export_connection(MAIN, PASSWORD)
        assert first != second
        assert first.startswith("lcx1.")
        assert SECRET not in first

    def test_a_wrong_password_is_told(self) -> None:
        with pytest.raises(TransferError, match="wrong password") as error:
            import_connection(export_connection(MAIN, PASSWORD), "wrong horse")
        assert "wrong horse" not in str(error.value)

    def test_the_time_limit_is_told(self, monkeypatch: pytest.MonkeyPatch) -> None:
        text = export_connection(MAIN, PASSWORD, hours=24)
        opened = import_connection(text, PASSWORD)
        assert not opened.expired
        now = time.time()
        monkeypatch.setattr(time, "time", lambda: now + 25 * 3600)
        with pytest.raises(ExpiredError, match="expired"):
            import_connection(text, PASSWORD)
        with pytest.raises(ExpiredError):
            opened.source()

    def test_line_breaks_of_a_messenger_do_no_harm(self) -> None:
        text = export_connection(MAIN, PASSWORD)
        assert import_connection(f" {text[:60]}\r\n{text[60:]}\n", PASSWORD).secret == SECRET

    @pytest.mark.parametrize("text", ["", "hello", "lcx2.AAAA", "lcx1.", "lcx1.A", "lcx1.привет"])
    def test_a_foreign_text_is_refused(self, text: str) -> None:
        with pytest.raises(TransferError):
            import_connection(text, PASSWORD)

    def test_a_cut_text_is_refused(self) -> None:
        with pytest.raises(TransferError, match="damaged"):
            import_connection(export_connection(MAIN, PASSWORD)[:-4], PASSWORD)

    def test_an_imported_connection_is_not_exported_again(self, tmp_path: Path) -> None:
        store = ConnectionStore(tmp_path / "c.json", keychain=MemoryKeychain())
        store.save([import_connection(export_connection(MAIN, PASSWORD, hours=1), PASSWORD)])
        [saved] = store.load()
        assert saved.imported
        assert saved.expires is not None
        with pytest.raises(TransferError, match="again"):
            export_connection(saved, PASSWORD)

    def test_a_short_password_is_refused(self) -> None:
        with pytest.raises(TransferError, match="at least 8"):
            export_connection(MAIN, "short")


def test_connections_saved_before_sharing_existed_still_load() -> None:
    old = {k: v for k, v in MAIN.to_dict().items() if k not in ("imported", "expires")}
    assert Connection.from_dict(old) == MAIN
