import asyncio
import dataclasses
import json
from collections.abc import Callable, Coroutine
from typing import Any

import pytest
from websockets.asyncio.client import connect

from lamacast.analysis import Spawn, SpawnKind, Stats, Vehicle, VehicleKind
from lamacast.model import (
    AnyEvent,
    Frame,
    GameMode,
    MatchStart,
    Score,
    Side,
    event_from_dict,
    frame_from_dict,
)
from lamacast.service import LivePacing, ObservationSession, StreamHub, StreamServer, protocol
from lamacast.service.server import is_loopback
from lamacast.sources import SourceEndedError
from tests.test_service import frame, kill

type Message = dict[str, Any]


def frame_on(map_name: str, second: int) -> Frame:
    base = frame(second)
    return Frame(base.t, dataclasses.replace(base.session, map_name=map_name), base.players)


class QueueSource:
    """Hands out frames as the test puts them in; None ends the stream."""

    def __init__(self) -> None:
        self.items: asyncio.Queue[tuple[Frame, list[AnyEvent]] | None] = asyncio.Queue()
        self._events: list[AnyEvent] = []

    def put(self, second: int, *events: AnyEvent) -> None:
        self.items.put_nowait((frame(second), list(events)))

    def end(self) -> None:
        self.items.put_nowait(None)

    async def read_frame(self) -> Frame:
        item = await self.items.get()
        if item is None:
            raise SourceEndedError("done")
        found, self._events = item
        return found

    async def read_events(self) -> list[AnyEvent]:
        return self._events


class Stream:
    """A running session with a hub, fed by a QueueSource."""

    def __init__(self, client_queue: int = 120) -> None:
        self.source = QueueSource()
        self.session = ObservationSession(self.source, pacing=LivePacing(0))
        self.hub = StreamHub(self.session, client_queue)
        self._tasks: list[asyncio.Task[None]] = []

    def start(self) -> None:
        self._tasks = [
            asyncio.create_task(self.session.run()),
            asyncio.create_task(self.hub.run()),
        ]

    async def finish(self) -> None:
        self.source.end()
        await asyncio.gather(*self._tasks)


async def until(condition: Callable[[], bool]) -> None:
    async with asyncio.timeout(5):
        while not condition():
            await asyncio.sleep(0.01)


def run[R](test: Callable[[], Coroutine[Any, Any, R]]) -> R:
    return asyncio.run(test())


def decode(text: str | None) -> Message:
    assert text is not None
    message: Message = json.loads(text)
    return message


def event_times(messages: list[Message]) -> list[int]:
    """Event times as a client sees them: a snapshot replaces what came before it."""
    times: list[int] = []
    for message in messages:
        if message["type"] == "snapshot":
            times = []
        times += [event["t"] for event in message.get("events", [])]
    return times


# protocol


def test_an_update_carries_the_frame_and_events_in_the_fields_of_the_recording() -> None:
    async def go() -> Message:
        stream = Stream()
        _, client = stream.hub.join()
        stream.start()
        stream.source.put(1, kill(1000))
        message = decode(await anext(client))
        await stream.finish()
        return message

    message = run(go)
    assert message["type"] == "update"
    assert frame_from_dict(message["frame"]) == frame(1)
    assert [event_from_dict(e) for e in message["events"]] == [kill(1000)]
    assert message["allies"]["size"] == 1
    assert {"spawns", "vehicles", "axis"} <= message.keys()
    assert message["active_points"] == [None] * 5


def test_analysis_results_become_plain_data() -> None:
    spawn = Spawn(10.4, -20.6, Side.AXIS, SpawnKind.GARRISON, 5000, 3, "B", frozenset({"B", "A"}))
    vehicle = Vehicle(Side.ALLIES, "TANK", 1, 2, VehicleKind.ARMOR, ("7", "8"))
    stats = Stats(size=2, kills=3, deaths=1, team_kills=0, score=Score(combat=40))

    assert protocol.spawn_to_dict(spawn) == {
        "x": 10,
        "y": -21,
        "side": "axis",
        "kind": "garrison",
        "last_seen": 5000,
        "count": 3,
        "unit": "B",
        "units": ["A", "B"],
    }
    assert protocol.vehicle_to_dict(vehicle)["crew"] == ["7", "8"]
    assert protocol.stats_to_dict(stats)["score"] == {
        "combat": 40,
        "offense": 0,
        "defense": 0,
        "support": 0,
    }


def test_hello_names_the_protocol_and_the_source() -> None:
    message = decode(protocol.hello("replay", "team"))
    assert message["type"] == "hello"
    assert message["protocol"] == protocol.PROTOCOL_VERSION
    assert message["source"] == "replay"


# hub


def test_a_client_before_the_first_update_gets_no_snapshot() -> None:
    async def go() -> str | None:
        stream = Stream()
        state, _ = stream.hub.join()
        return state

    assert run(go) is None


def test_a_late_client_gets_every_event_so_far_and_then_only_new_ones() -> None:
    async def go() -> list[Message]:
        stream = Stream()
        _, early = stream.hub.join()
        stream.start()
        stream.source.put(1, kill(1000))
        stream.source.put(2, kill(2000))
        await anext(early)
        await anext(early)
        state, late = stream.hub.join()
        stream.source.put(3, kill(3000))
        messages = [decode(state), decode(await anext(late))]
        await stream.finish()
        return messages

    snapshot, update = run(go)
    assert snapshot["type"] == "snapshot"
    assert snapshot["frame"]["t"] == 2000
    assert [e["t"] for e in snapshot["events"]] == [1000, 2000]
    assert [e["t"] for e in update["events"]] == [3000]


def test_a_snapshot_holds_only_the_events_of_the_current_match() -> None:
    async def go() -> tuple[Message, Message]:
        stream = Stream()
        _, early = stream.hub.join()
        stream.start()
        stream.source.put(1, kill(1000))
        stream.source.put(2, MatchStart(t=2000, at=None, map_name="FOY", mode=GameMode.WARFARE))
        stream.source.put(3, kill(3000))
        for _ in range(3):
            await anext(early)
        after_start = decode(stream.hub.join()[0])
        stream.source.items.put_nowait((frame_on("utahbeach_warfare", 4), [kill(4000)]))
        await anext(early)
        after_new_map = decode(stream.hub.join()[0])
        await stream.finish()
        return after_start, after_new_map

    after_start, after_new_map = run(go)
    assert [e["t"] for e in after_start["events"]] == [2000, 3000]
    assert [e["t"] for e in after_new_map["events"]] == [4000]


def test_a_client_that_lags_too_far_loses_updates_and_knows_it() -> None:
    async def go() -> int:
        stream = Stream(client_queue=2)
        _, client = stream.hub.join()
        stream.start()
        for second in range(1, 6):
            stream.source.put(second)
        await until(lambda: client.dropped >= 3)
        dropped = client.dropped
        await stream.finish()
        return dropped

    assert run(go) == 3


def test_a_client_after_the_end_gets_the_last_state_and_the_end() -> None:
    async def go() -> tuple[Message, list[str], str]:
        stream = Stream()
        stream.start()
        stream.source.put(1, kill(1000))
        await stream.finish()
        state, client = stream.hub.join()
        return decode(state), [m async for m in client], stream.hub.reason

    snapshot, rest, reason = run(go)
    assert snapshot["frame"]["t"] == 1000
    assert rest == []
    assert reason == "match"


class SlowConnection:
    """Stands in for a client connection whose sends wait until the test lets them through."""

    def __init__(self) -> None:
        self.sent: list[Message] = []
        self.open = asyncio.Event()
        self.open.set()

    async def send(self, text: str) -> None:
        await self.open.wait()
        self.sent.append(decode(text))

    async def close(self) -> None:
        pass


def test_a_client_that_fell_behind_starts_over_from_a_snapshot_without_losing_events() -> None:
    async def go() -> list[Message]:
        stream = Stream(client_queue=2)
        server = StreamServer(stream.hub, "live")
        connection = SlowConnection()
        stream.start()
        feeder = asyncio.create_task(server._feed(connection, stream.hub))  # type: ignore[arg-type]
        await until(lambda: len(connection.sent) == 1)
        stream.source.put(1, kill(1000))
        await until(lambda: len(connection.sent) == 2)
        connection.open.clear()
        for second in range(2, 8):
            stream.source.put(second, kill(second * 1000))
        await until(lambda: stream.source.items.empty())
        await asyncio.sleep(0.05)
        connection.open.set()
        stream.source.put(8, kill(8000))
        await stream.finish()
        await feeder
        return connection.sent

    sent = run(go)
    kinds = [message["type"] for message in sent]
    assert kinds[:2] == ["hello", "update"]
    assert "snapshot" in kinds
    assert kinds[-1] == "end"
    assert event_times(sent) == [second * 1000 for second in range(1, 9)]


# server


async def handshake(
    port: int, path: str = "/stream", host: str | None = None, origin: str | None = None
) -> int:
    """Status of a WebSocket opening request with the given headers."""
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    lines = [
        f"GET {path} HTTP/1.1",
        f"Host: {host or f'127.0.0.1:{port}'}",
        "Upgrade: websocket",
        "Connection: Upgrade",
        "Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==",
        "Sec-WebSocket-Version: 13",
    ]
    if origin:
        lines.append(f"Origin: {origin}")
    writer.write(("\r\n".join(lines) + "\r\n\r\n").encode())
    status = int((await reader.readline()).split()[1])
    writer.close()
    return status


def test_a_client_receives_hello_the_updates_and_the_end() -> None:
    async def go() -> list[Message]:
        stream = Stream()
        async with (
            StreamServer(stream.hub, "live", port=0) as server,
            connect(server.url) as client,
        ):
            hello = decode(str(await client.recv()))
            stream.start()
            stream.source.put(1, kill(1000))
            stream.source.put(2)
            await stream.finish()
            return [hello] + [decode(str(text)) async for text in client]

    messages = run(go)
    assert [m["type"] for m in messages] == ["hello", "update", "update", "end"]
    assert messages[-1]["reason"] == "match"


def test_a_client_joining_mid_stream_starts_from_a_snapshot() -> None:
    async def go() -> list[str]:
        stream = Stream()
        _, first = stream.hub.join()
        stream.start()
        stream.source.put(1, kill(1000))
        await anext(first)
        async with (
            StreamServer(stream.hub, "live", port=0) as server,
            connect(server.url) as client,
        ):
            kinds = [decode(str(await client.recv()))["type"] for _ in range(2)]
            await stream.finish()
            return kinds + [decode(str(text))["type"] async for text in client]

    assert run(go) == ["hello", "snapshot", "end"]


def test_closing_the_server_ends_the_stream_for_clients_that_wait() -> None:
    async def go() -> None:
        stream = Stream()
        stream.start()
        async with StreamServer(stream.hub, "live", port=0) as server:
            client = await connect(server.url)
            await client.recv()
        async with asyncio.timeout(5):
            await client.wait_closed()
        await stream.finish()

    run(go)


def test_a_client_that_vanishes_is_not_an_error(caplog: pytest.LogCaptureFixture) -> None:
    async def go() -> None:
        stream = Stream()
        stream.start()
        async with StreamServer(stream.hub, "live", port=0) as server:
            client = await connect(server.url)
            await client.recv()
            client.transport.abort()
            await asyncio.sleep(0.1)
        await stream.finish()

    run(go)
    assert not [r for r in caplog.records if r.levelname == "ERROR"]


def test_the_server_listens_only_on_loopback_by_default() -> None:
    async def go() -> str:
        stream = Stream()
        async with StreamServer(stream.hub, "live", port=0) as server:
            return str(server._server.sockets[0].getsockname()[0])  # type: ignore[union-attr]

    assert run(go) == "127.0.0.1"


@pytest.mark.parametrize(
    ("request_options", "status"),
    [
        ({}, 101),
        ({"path": "/"}, 404),
        ({"host": "attacker.example:{port}"}, 403),
        ({"host": "localhost:{port}"}, 101),
        ({"origin": "https://attacker.example"}, 403),
        ({"origin": "http://127.0.0.1:{port}"}, 101),
        ({"origin": "http://localhost:5173"}, 101),
    ],
)
def test_requests_from_unknown_hosts_and_pages_are_refused(
    request_options: dict[str, str], status: int
) -> None:
    async def go() -> int:
        stream = Stream()
        options = StreamServer(stream.hub, "live", port=0, origins=["http://localhost:5173/"])
        async with options as server:
            filled = {key: value.format(port=server.port) for key, value in request_options.items()}
            return await handshake(server.port, **filled)

    assert run(go) == status


@pytest.mark.parametrize(
    ("path", "status"),
    [("/stream", 401), ("/stream?token=nope", 401), ("/stream?token=s3cret", 101)],
)
def test_a_token_is_required_when_set(path: str, status: int) -> None:
    async def go() -> int:
        stream = Stream()
        async with StreamServer(stream.hub, "live", port=0, token="s3cret") as server:
            return await handshake(server.port, path=path)

    assert run(go) == status


def test_loopback_addresses() -> None:
    assert is_loopback("127.0.0.1")
    assert is_loopback("::1")
    assert is_loopback("localhost")
    assert not is_loopback("0.0.0.0")
    assert not is_loopback("192.168.1.5")
