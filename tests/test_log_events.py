from typing import Any

import pytest

from lamacast.model import (
    AdminCam,
    AnyEvent,
    Ban,
    Chat,
    ChatChannel,
    Connect,
    Disconnect,
    GameMode,
    Kick,
    Kill,
    LogLine,
    MatchEnd,
    MatchStart,
    Side,
    TeamSwitch,
)
from lamacast.sources.log_parse import parse_event, split_line
from lamacast.sources.log_poll import LogPoller

ID1 = "76561198000000001"
ID2 = "76561198000000002"
KILL = f"KILL: Yato(Allies/{ID1}) -> Neon(Axis/{ID2}) with M1 GARAND"
SECONDS = 1768743533


def entry(body: str, seconds: int = SECONDS, ago: str = "449 ms") -> dict[str, str]:
    return {"timestamp": "2026-01-18T13:38:53", "message": f"[{ago} ({seconds})] {body}"}


def parse(body: str) -> AnyEvent | None:
    return parse_event(SECONDS, body, 5000)


def test_split_line_drops_the_changing_bracket() -> None:
    assert split_line(f"[1.05 sec ({SECONDS})] {KILL}") == (SECONDS, KILL)
    assert split_line("not a log line") is None


def test_kill_keeps_weapon_sides_and_times() -> None:
    event = parse(KILL)
    assert event == Kill(
        t=5000,
        at=SECONDS * 1000,
        killer=_ref(ID1, "Yato", Side.ALLIES),
        victim=_ref(ID2, "Neon", Side.AXIS),
        weapon="M1 GARAND",
    )


def _ref(player_id: str, name: str, side: Side = Side.NONE) -> Any:
    from lamacast.model import PlayerRef

    return PlayerRef(player_id, name, side)


def test_team_kill_is_marked() -> None:
    event = parse(f"TEAM KILL: Yato(Allies/{ID1}) -> Neon(Allies/{ID2}) with BAZOOKA")
    assert isinstance(event, Kill)
    assert event.team_kill


def test_weapon_missing_from_the_catalog_is_still_a_kill() -> None:
    event = parse(f"KILL: Yato(Allies/{ID1}) -> Neon(Axis/{ID2}) with M1903 SPRINGFIELD")
    assert isinstance(event, Kill)
    assert event.weapon == "M1903 SPRINGFIELD"


def test_team_and_unit_chat() -> None:
    team = parse(f"CHAT[Team][Yato(Allies/{ID1})]: push left")
    unit = parse(f"CHAT[Unit][Yato(Allies/{ID1})]: <b>hi</b>")
    assert isinstance(team, Chat)
    assert (team.channel, team.text) == (ChatChannel.TEAM, "push left")
    assert isinstance(unit, Chat)
    assert (unit.channel, unit.text) == (ChatChannel.UNIT, "<b>hi</b>")


def test_connection_and_admin_camera_events() -> None:
    assert isinstance(parse(f"CONNECTED Yato ({ID1})"), Connect)
    assert isinstance(parse(f"DISCONNECTED Yato ({ID1})"), Disconnect)
    entered = parse(f"Player [Yato ({ID1})] Entered Admin Camera")
    left = parse(f"Player [Yato ({ID1})] Left Admin Camera")
    assert isinstance(entered, AdminCam)
    assert entered.entered
    assert isinstance(left, AdminCam)
    assert not left.entered


def test_team_switch_kick_and_ban() -> None:
    switch = parse("TEAMSWITCH Yato (None > Axis)")
    assert switch == TeamSwitch(
        t=5000, at=SECONDS * 1000, name="Yato", old=Side.NONE, new=Side.AXIS
    )
    kick = parse("KICK: [Yato] has been kicked. [YOU WERE KICKED FOR BEING IDLE]")
    ban = parse("BAN: [Yato] has been banned. [cheating]")
    assert isinstance(kick, Kick)
    assert kick.reason == "YOU WERE KICKED FOR BEING IDLE"
    assert isinstance(ban, Ban)
    assert ban.reason == "cheating"


def test_match_start_and_end() -> None:
    start = parse("MATCH START FOY Warfare")
    end = parse("MATCH ENDED `FOY Warfare` ALLIED (3 - 2) AXIS")
    assert isinstance(start, MatchStart)
    assert (start.map_name, start.mode) == ("FOY", GameMode.WARFARE)
    assert isinstance(end, MatchEnd)
    assert (end.allied_score, end.axis_score) == (3, 2)


@pytest.mark.parametrize(
    "body",
    [
        "VOTESYS: Player [Yato] Started a vote of type (PVR_Kick_Abuse) against [Neon]. VoteID: [3]",  # noqa: E501
        "VOTESYS: Vote [3] completed. Result: PVR_Kick_Abuse",
        "MESSAGE: player [Yato], content [hello]",
        "SOMETHING NEW THE GAME ADDED",
    ],
)
def test_lines_we_do_not_model_are_kept_as_written(body: str) -> None:
    event = parse(body)
    assert isinstance(event, LogLine)
    assert event.text == body


def test_an_empty_line_says_nothing() -> None:
    assert parse("") is None


def line(i: int) -> str:
    return f"CONNECTED Player{i} ({ID1})"


def seconds_of(events: list[AnyEvent]) -> list[int]:
    return [e.at // 1000 for e in events if e.at is not None]


def test_overlapping_answers_deliver_each_event_once() -> None:
    poller = LogPoller()
    first = poller.accept([entry(line(1), 100), entry(line(2), 101)], now=0, t=0)
    second = poller.accept([entry(line(2), 101), entry(line(3), 102)], now=1, t=1000)
    third = poller.accept([entry(line(2), 101), entry(line(3), 102), entry(line(4), 103)], 2, 2000)
    assert seconds_of(first) == [100, 101]
    assert seconds_of(second) == [102]
    assert seconds_of(third) == [103]


def test_the_changing_bracket_does_not_make_a_line_new() -> None:
    poller = LogPoller()
    assert len(poller.accept([entry(KILL, ago="449 ms")], 0, 0)) == 1
    assert poller.accept([entry(KILL, ago="2.5 sec")], 1, 1000) == []


def test_identical_lines_in_one_second_are_all_delivered() -> None:
    poller = LogPoller()
    assert len(poller.accept([entry(KILL), entry(KILL)], 0, 0)) == 2
    assert poller.accept([entry(KILL), entry(KILL)], 1, 1000) == []
    assert len(poller.accept([entry(KILL), entry(KILL), entry(KILL)], 2, 2000)) == 1


def test_a_line_that_arrives_late_is_still_delivered() -> None:
    poller = LogPoller()
    poller.accept([entry(line(1), 100), entry(line(3), 102)], 0, 0)
    late = poller.accept([entry(line(1), 100), entry(line(2), 101), entry(line(3), 102)], 1, 1000)
    assert seconds_of(late) == [101]


def test_unreadable_entries_do_not_stop_the_stream() -> None:
    entries: list[Any] = [
        entry("VOTESYS: Vote [3] completed. Result: PVR_Kick_Abuse", 100),
        {"timestamp": "x"},
        "garbage",
        None,
        {"message": "no bracket here"},
        entry(line(1), 101),
    ]
    assert seconds_of(LogPoller().accept(entries, 0, 0)) == [100, 101]


def test_event_times_keep_their_gaps_and_end_at_now() -> None:
    entries = [entry(line(1), 100), entry(line(2), 103), entry(line(3), 104)]
    events = LogPoller().accept(entries, now=50, t=9000)
    assert [e.t for e in events] == [5000, 8000, 9000]


def test_event_time_never_goes_below_zero() -> None:
    events = LogPoller().accept([entry(line(1), 100), entry(line(2), 200)], 0, 5000)
    assert [e.t for e in events] == [0, 5000]


def test_window_covers_the_gap_since_the_last_poll() -> None:
    poller = LogPoller(overlap=10, max_window=300)
    assert poller.window(now=0) == 10
    poller.accept([], now=0, t=0)
    assert poller.window(now=1.2) == 12
    assert poller.window(now=60) == 70
    assert poller.window(now=10_000) == 300


def test_old_lines_are_forgotten_but_recent_ones_are_not() -> None:
    poller = LogPoller(overlap=10, max_window=60)
    poller.accept([entry(line(1), 100)], 0, 0)
    poller.accept([entry(line(2), 1000)], 1, 1000)
    assert len(poller._delivered) == 1
    assert poller.accept([entry(line(2), 1000)], 2, 2000) == []
