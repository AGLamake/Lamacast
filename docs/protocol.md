# Stream protocol

`lamacast serve` streams a live server or a recording over WebSocket. The app window, the web UI
and any other client read the same stream. This page describes version 1.

```bash
uv run lamacast serve --host 203.0.113.5 --port 7779     # live, password from LAMACAST_RCON_PASSWORD
uv run lamacast serve --replay match.lcast --speed 4     # a recording, four times faster
```

The stream is at `ws://127.0.0.1:7790/stream`. Change the address with `--listen` and
`--listen-port`.

## Who sees what

By default the stream carries everything as it happens, which is for the server's admins only.
Two options make a stream for others. What they hide never leaves the program, so no client can
ask for it.

| | default | `--public [MINUTES]` | `--team-of PLAYER_ID` |
|---|---|---|---|
| Delay | none | 5 minutes, from 3 to 60 | none |
| Positions, squads, roles, vehicles | both teams | both teams | the player's team |
| Garrisons and outposts | both teams | none | the player's team |
| Names, kills, deaths, match score | yes | yes | yes |
| Level and score of a player | yes | yes | the player's team |
| Chat, admin camera, kicks, bans, raw log lines | yes | no | no |
| Player ids | yes | numbers made up for the stream | numbers made up for the stream |

- A delayed stream holds back everything, the end of the match too. A client that connects before
  the delay has passed gets `hello` and then nothing until the first update is due.
- `--team-of` follows the player when they change sides. While they are not on the server or have
  no team, positions of both teams are hidden.
- Hidden fields keep their place in the messages with an empty value: `null` for a position, `""`
  for a squad, `[]` for `spawns`.

## Who may connect

The server listens on `127.0.0.1` unless told otherwise. A live stream shows every player of both
teams in real time, so it is meant for the server's admins only.

Any program on the computer, and any web page open in its browser, can reach a local port. So the
server checks every request:

- **Host.** On a loopback address the `Host` header must be `127.0.0.1:<port>`, `localhost:<port>`
  or `[::1]:<port>`. A page that rebinds its own domain to `127.0.0.1` is refused.
- **Origin.** Browsers send `Origin`. It must be the server itself (`http://127.0.0.1:<port>`,
  `http://localhost:<port>`) or a page named with `--allow-origin`, such as the Vite dev server:
  `--allow-origin http://localhost:5173`. Clients that are not browsers send no `Origin` and pass.
- **Token.** With `LAMACAST_STREAM_TOKEN` set, a client must add `?token=<token>` to the address.
  When the server listens beyond this computer (`--listen 0.0.0.0`) and no token is set, it makes
  one up and prints the full address with it.

A refused request gets a plain HTTP answer: 404 for another path, 403 for a wrong host or origin,
401 for a missing or wrong token.

## Messages

Every message is a JSON object in a text frame, with its kind in `type`. The server sends; the
client sends nothing. Messages from the client are read and ignored; one larger than 4 KiB
closes the connection.

A connection goes like this:

```
hello
snapshot          only if the stream has already started
update            once a poll interval for a live server
update            ...
snapshot          if the client fell behind, the state starts over
update            ...
end               then the server closes the connection
```

### hello

The first message on every connection.

```json
{"type": "hello", "protocol": 1, "app": "0.1.0", "source": "live", "view": "admin"}
```

- `protocol` — version of this protocol. A client that does not know it should say so and close.
- `app` — version of Lamacast that sends the stream.
- `source` — `live` for a game server, `replay` for a recording.
- `view` — what the stream shows: `admin` for everything, `public` or `team` for the streams of
  `--public` and `--team-of`. The minimap overlay draws a live stream only if it is `public` or
  `team`.

### update

One poll of the server, or one frame of a recording.

```json
{
  "type": "update",
  "frame": {"t": 61000, "session": {...}, "players": [...]},
  "events": [{"type": "kill", "t": 60400, ...}],
  "spawns": [...],
  "vehicles": [...],
  "active_points": [null, "...", null, null, null],
  "allies": {...},
  "axis": {...}
}
```

- `frame` — the whole state of the match at `t`: the session and every player. Field names are
  the same as in a `.lcast` frame: `t` is milliseconds from the start of the stream, positions
  are world centimetres `[x, y, z]`, `null` for a player who is not on the map.
- `events` — events that came with this frame, each at most once over the stream. Fields are as
  in a `.lcast` event row. Types this client does not know should be skipped.
- `spawns` — garrisons and outposts guessed from where players appear:
  `{"x", "y", "side", "kind": "garrison" | "outpost", "last_seen", "count", "unit", "units"}`,
  `x` and `y` in world centimetres, `last_seen` in stream milliseconds.
- `vehicles` — vehicles guessed from squad mates sharing a position:
  `{"x", "y", "side", "unit", "kind": "transport" | "armor" | "artillery", "crew"}`, `crew`
  holding player ids.
- `active_points` — id of the point in play in each of the five rows, row 0 at the low end of the
  map, guessed from who stood where when the row was taken; `null` while it is not known. Points
  stay the same for a match. In Conquest and Skirmish all points are in play and all five are `null`.
- `allies`, `axis` — totals of each side:
  `{"size", "kills", "deaths", "team_kills", "score": {"combat", "offense", "defense", "support"}}`.

`t` starts at 0 on every live connection of the server to the game, and at 0 at the start of a
recording.

### snapshot

The same fields as `update`, but `events` holds every event of the current match so far: the
history starts over with a `match_start` event or a new map. A client
replaces everything it holds with a snapshot.

A client that connects after the stream has started gets a snapshot right after `hello`. A client
that falls more than about 120 updates behind loses the updates in between and gets a new
snapshot instead, so it never misses an event.

### end

The stream is over; the server closes the connection after it.

```json
{"type": "end", "reason": "match"}
```

`reason` is `match` when the recording or the source came to its end, `stopped` when the server
was stopped (Ctrl+C) and `error` when the source failed for good, for example after a lost
connection to the game server. `lamacast serve` exits after the end; a server kept running
gives a client that connects later `hello`, the last `snapshot` and `end`.

## Compatibility

New fields may appear in any message, and new event types in `events`; clients ignore what they
do not know. Removing or changing a field raises `protocol`.
