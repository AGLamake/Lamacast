# The .lcast format

A recording of one match: the state of the server about once a second, and the events between. This page
describes version 1. The code is in `lamacast/recording/` (Python, reads and writes) and
`web/src/recording/` (TypeScript, reads).

To look inside, unpack it with any gzip tool. The result is text with one JSON object per line:

```bash
gzip -dc < match.lcast | head -n 3
```

## Blocks

The file is a chain of gzip members, called blocks here. Each can be unpacked without the others.

| Block | Holds |
|---|---|
| first | the `head` row |
| middle ones, *chunks* | about 30 seconds of the match, starting with a `key` row |
| last | the `end` row |

A file without the last block was cut off, for example by a crash. It reads fine up to its last whole block.

Every block carries its size and start time in the gzip extra field, so a reader finds all blocks without
unpacking them and jumps to any moment by opening one chunk. A block starts like this, numbers little-endian:

| Bytes | Value |
|---|---|
| 10 | gzip header `1f 8b 08 04 00 00 00 00 00 ff` |
| 2 | length of the extra field: 12 |
| 2 | `LC` |
| 2 | length of the data after it: 8 |
| 4 | size of the whole block in bytes, this header included |
| 4 | start time in milliseconds |

Then come the deflate data and the usual gzip ending, CRC32 and plain size. A reader should refuse a block
that unpacks to more than 16 MiB.

## Rows

`k` says what a row is. Times `t` are milliseconds from the start of the recording.

### head

```json
{"k":"head","format":"lcast","version":1,"app":"lamacast 0.1.0","started":1700000000000,"game":"hll","scale":10,"server":"Test server","map":"foy_warfare"}
```

- `started`: Unix time of the start, in milliseconds.
- `scale`: centimetres in one unit of a stored position.
- `server`, `map`: as in the first frame.

### key

The whole state. A reader forgets everything before it.

```json
{"k":"key","t":0,"s":{"server":"Test server","map":"foy_warfare","mode":"warfare",...},"p":{"0":{"id":"1","name":"Anna","side":"allies",...,"pos":[10,20,0]}}}
```

- `s`: the session: `server`, `map`, `mode`, `allied_faction`, `axis_faction`, `allied_score`, `axis_score`,
  `morale` (`[initial, allies, axis]`, or `null` outside Conquest), `match_time` and `remaining_time` in
  seconds, `allied_players`, `axis_players`, `max_players`, `queue`, `max_queue`.
- `p`: players by number. A player keeps the number for the whole file. Fields: `id`, `name`, `side`
  (`allies`, `axis`, `none`), `faction`, `clantag`, `unit`, `role`, `loadout`, `level`, `kills`, `deaths`,
  `team_kills`, `vehicles_destroyed`, `combat_score`, `offense_score`, `defense_score`, `support_score`,
  `pos`.
- `pos`: `[x, y, z]` in units of `scale`, or `null` while the player is not on the map.

### frame

What changed since the row before. Parts with nothing in them are left out.

```json
{"k":"frame","t":1000,"s":{"match_time":1},"p":{"3":{"kills":2}},"m":[0,5,-2,0,1,0,14,0],"l":[7]}
```

- `s`: changed session fields.
- `p`: changed fields of players, or all fields of a new one.
- `m`: players who only moved, four numbers each: player number, then the change of x, y and z.
- `l`: numbers of players who left.

Apply them in this order: `s`, `p`, `m`, `l`.

### event

```json
{"k":"event","type":"kill","t":1000,"at":1700000001000,"by":{"id":"2","name":"Boris","side":"axis"},"to":{"id":"1","name":"Anna","side":"allies"},"weapon":"MG 42","team_kill":false}
```

`at` is the server's Unix time in milliseconds, or `null`. Events are stored in the chunk that was open when
they arrived, which may be later than their `t`, so sort them after reading.

### end

```json
{"k":"end","t":5400000,"reason":"match"}
```

`reason` is `match`, `stopped` (by the user) or `error`.

## Events

A *player* below is `{"id", "name", "side"}`.

| `type` | Fields | Meaning |
|---|---|---|
| `kill` | `by`, `to` (players), `weapon`, `team_kill` | |
| `chat` | `player`, `channel` (`team`, `unit`), `text`, `unit` | |
| `connect`, `disconnect` | `player` | |
| `team_switch` | `name`, `old`, `new` (sides) | the server gives no id |
| `admin_cam` | `player`, `entered` | |
| `kick`, `ban` | `name`, `reason` | the server gives no id |
| `match_start` | `map`, `mode` | |
| `match_end` | `map`, `mode`, `allied_score`, `axis_score` | |
| `warmup_end` | | |
| `objective` | `side`, `allied_score`, `axis_score` | a point was taken; the score is the new one |
| `role_change`, `unit_switch`, `level_up` | `player`, `old`, `new` | an empty unit means no squad |
| `unit_created`, `unit_disbanded` | `side`, `unit` | |
| `player_score` | `player`, `score` (`combat`, `offense`, `defense`, `support`), `kills`, `deaths` | when a player leaves or the match ends |
| `log` | `text` | a server log line Lamacast does not know, as it came |

## Compatibility

- A reader skips rows, fields and event types it does not know, so adding them keeps `version`.
- Changing or removing something raises `version`. A reader refuses a file with a higher version than its own.
- Both readers are tested on the same files, in `tests/fixtures/lcast/`. `scripts/gen_lcast_fixtures.py`
  writes them again after a change of the format.

A recording holds player ids and the whole chat. Keep that in mind when you share one.
