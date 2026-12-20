import asyncio
import base64
import gzip
import json
import logging
from pathlib import Path

import pytest

from lamacast import cli
from lamacast.connections import (
    Connection,
    ConnectionsError,
    ConnectionStore,
    Kind,
    MasterPasswordError,
    system_keychain,
)
from lamacast.connections import store as store_module
from lamacast.sources import CrconSource, RconSource, SourceAuthError
from tests.fake_crcon import FakeCrcon
from tests.fake_rcon import FakeRconServer

PASSWORD = "rcon-pass-7f3a"
TOKEN = "crcon-token-91bc"


class MemoryKeychain:
    def __init__(self) -> None:
        self.entries: dict[tuple[str, str], str] = {}

    def get_password(self, service: str, username: str) -> str | None:
        return self.entries.get((service, username))

    def set_password(self, service: str, username: str, password: str) -> None:
        self.entries[service, username] = password


@pytest.fixture(autouse=True)
def quick_scrypt(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(store_module, "SCRYPT", {"n": 2**10, "r": 8, "p": 1})


def rcon(name: str = "Main", secret: str = PASSWORD) -> Connection:
    return Connection(name, Kind.RCON, "10.0.0.5:7779", secret)


def crcon() -> Connection:
    return Connection("Panel", Kind.CRCON, "https://crcon.example.org", TOKEN)


def test_connections_come_back_as_saved(tmp_path: Path) -> None:
    store = ConnectionStore(tmp_path / "c.json", keychain=MemoryKeychain())
    saved = [rcon(), crcon()]
    store.save(saved)
    assert store.load() == saved


def test_no_file_means_no_connections(tmp_path: Path) -> None:
    assert ConnectionStore(tmp_path / "c.json", keychain=MemoryKeychain()).load() == []


def test_secrets_are_not_in_the_file(tmp_path: Path) -> None:
    path = tmp_path / "c.json"
    ConnectionStore(path, keychain=MemoryKeychain()).save([rcon(), crcon()])
    text = path.read_text("utf-8")
    for secret in (PASSWORD, TOKEN, "10.0.0.5", "crcon.example.org", "Main"):
        assert secret not in text


def test_the_key_lives_in_the_keychain_not_beside_the_file(tmp_path: Path) -> None:
    keychain = MemoryKeychain()
    ConnectionStore(tmp_path / "c.json", keychain=keychain).save([rcon()])
    assert list(keychain.entries) == [("Lamacast", "connections-key")]
    assert [p.name for p in tmp_path.iterdir()] == ["c.json"]


def test_each_save_seals_with_a_fresh_nonce(tmp_path: Path) -> None:
    path = tmp_path / "c.json"
    store = ConnectionStore(path, keychain=MemoryKeychain())
    store.save([rcon()])
    first = json.loads(path.read_text("utf-8"))
    store.save([rcon()])
    second = json.loads(path.read_text("utf-8"))
    assert first["nonce"] != second["nonce"]


def test_another_keychain_cannot_open_the_file(tmp_path: Path) -> None:
    path = tmp_path / "c.json"
    ConnectionStore(path, keychain=MemoryKeychain()).save([rcon()])
    other = MemoryKeychain()
    other.set_password("Lamacast", "connections-key", "A" * 43 + "=")
    with pytest.raises(ConnectionsError):
        ConnectionStore(path, keychain=other).load()


def test_a_file_whose_key_is_gone_is_never_written_over(tmp_path: Path) -> None:
    path = tmp_path / "c.json"
    ConnectionStore(path, keychain=MemoryKeychain()).save([rcon()])
    before = path.read_bytes()
    stranger = ConnectionStore(path, keychain=MemoryKeychain())
    with pytest.raises(ConnectionsError, match="gone"):
        stranger.load()
    with pytest.raises(ConnectionsError):
        stranger.save([crcon()])
    assert path.read_bytes() == before


def test_a_changed_byte_is_noticed(tmp_path: Path) -> None:
    path = tmp_path / "c.json"
    keychain = MemoryKeychain()
    ConnectionStore(path, keychain=keychain).save([rcon()])
    box = json.loads(path.read_text("utf-8"))
    data = bytearray(base64.b64decode(box["data"]))
    data[0] ^= 1
    box["data"] = store_module.b64(bytes(data))
    path.write_text(json.dumps(box), "utf-8")
    with pytest.raises(ConnectionsError, match="damaged"):
        ConnectionStore(path, keychain=keychain).load()


@pytest.mark.parametrize("text", ["not json", "[]", '{"format": "other"}'])
def test_a_foreign_file_is_refused(tmp_path: Path, text: str) -> None:
    path = tmp_path / "c.json"
    path.write_text(text, "utf-8")
    with pytest.raises(ConnectionsError):
        ConnectionStore(path, keychain=MemoryKeychain()).load()


def test_a_file_of_another_version_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "c.json"
    keychain = MemoryKeychain()
    ConnectionStore(path, keychain=keychain).save([rcon()])
    box = json.loads(path.read_text("utf-8"))
    box["version"] = 2
    path.write_text(json.dumps(box), "utf-8")
    with pytest.raises(ConnectionsError, match="version"):
        ConnectionStore(path, keychain=keychain).load()


def test_without_a_keychain_a_master_password_locks_the_file(tmp_path: Path) -> None:
    path = tmp_path / "c.json"
    saved = [rcon()]
    with pytest.raises(MasterPasswordError):
        ConnectionStore(path).save(saved)
    ConnectionStore(path, password="correct horse").save(saved)
    assert PASSWORD not in path.read_text("utf-8")
    assert ConnectionStore(path, password="correct horse").load() == saved
    with pytest.raises(MasterPasswordError):
        ConnectionStore(path).load()
    with pytest.raises(ConnectionsError, match="wrong master password"):
        ConnectionStore(path, password="wrong").load()


def test_every_password_file_gets_its_own_salt(tmp_path: Path) -> None:
    salts = set()
    for name in ("a.json", "b.json"):
        ConnectionStore(tmp_path / name, password="same").save([rcon()])
        salts.add(json.loads((tmp_path / name).read_text("utf-8"))["key"]["salt"])
    assert len(salts) == 2


def test_put_replaces_by_id_and_remove_drops(tmp_path: Path) -> None:
    store = ConnectionStore(tmp_path / "c.json", keychain=MemoryKeychain())
    first, second = rcon(), crcon()
    store.put(first)
    store.put(second)
    renamed = Connection("Renamed", first.kind, first.address, "new-pass", id=first.id)
    store.put(renamed)
    assert store.load() == [second, renamed]
    store.remove(second.id)
    assert store.load() == [renamed]


def test_the_secret_stays_out_of_repr() -> None:
    connection = rcon()
    assert PASSWORD not in repr(connection)
    assert PASSWORD not in str([connection])


def test_a_connection_opens_the_source_of_its_kind() -> None:
    assert isinstance(rcon().source(), RconSource)
    assert isinstance(crcon().source(), CrconSource)
    assert (rcon().host, rcon().port) == ("10.0.0.5", 7779)


def record_through(connection: Connection, path: Path) -> None:
    async def go() -> None:
        task = asyncio.create_task(cli.record(connection.source(), path, 0.05))
        await asyncio.sleep(0.5)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(go())


def test_the_rcon_password_stays_out_of_logs_and_recordings(
    fake_rcon: FakeRconServer,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    capsys: pytest.CaptureFixture[str],
) -> None:
    caplog.set_level(logging.DEBUG)
    store = ConnectionStore(tmp_path / "c.json", keychain=MemoryKeychain())
    address = f"{fake_rcon.host}:{fake_rcon.port}"
    store.save([Connection("Fake", Kind.RCON, address, fake_rcon.password)])
    record_through(store.load()[0], tmp_path / "m.lcast")

    recording = gzip.decompress((tmp_path / "m.lcast").read_bytes()).decode()
    assert "foy_warfare" in recording
    output = capsys.readouterr()
    for place in (recording, caplog.text, output.out, output.err):
        assert fake_rcon.password not in place


def test_the_crcon_token_stays_out_of_logs_and_recordings(
    fake_crcon: FakeCrcon,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    capsys: pytest.CaptureFixture[str],
) -> None:
    caplog.set_level(logging.DEBUG)
    store = ConnectionStore(tmp_path / "c.json", keychain=MemoryKeychain())
    store.save([Connection("Fake", Kind.CRCON, fake_crcon.url, fake_crcon.token)])
    record_through(store.load()[0], tmp_path / "m.lcast")

    recording = gzip.decompress((tmp_path / "m.lcast").read_bytes()).decode()
    assert "foy_warfare" in recording
    output = capsys.readouterr()
    for place in (recording, caplog.text, output.out, output.err):
        assert fake_crcon.token not in place


def test_a_rejected_password_is_not_repeated_in_the_error(
    fake_rcon: FakeRconServer, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    wrong = Connection("Fake", Kind.RCON, f"{fake_rcon.host}:{fake_rcon.port}", "wrong-pass-55")

    async def go() -> None:
        async with wrong.source():
            pass

    with pytest.raises(SourceAuthError) as error:
        asyncio.run(go())
    assert "wrong-pass-55" not in str(error.value)
    assert "wrong-pass-55" not in caplog.text


def test_a_system_without_a_keychain_gives_none(monkeypatch: pytest.MonkeyPatch) -> None:
    import keyring
    from keyring.backends import fail

    no_keychain = fail.Keyring()  # type: ignore[no-untyped-call]
    monkeypatch.setattr(keyring, "get_keyring", lambda: no_keychain)
    assert system_keychain() is None


@pytest.mark.parametrize("stored", ["not base64!", "c2hvcnQ="])
def test_a_strange_keychain_entry_is_refused(tmp_path: Path, stored: str) -> None:
    keychain = MemoryKeychain()
    keychain.set_password("Lamacast", "connections-key", stored)
    with pytest.raises(ConnectionsError, match="something else"):
        ConnectionStore(tmp_path / "c.json", keychain=keychain).save([rcon()])
