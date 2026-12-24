# Lamacast

<img src="docs/images/logo.svg" width="128" alt="">

[Русский](README.ru.md)

Live map and match replays for Hell Let Loose. Lamacast records a match into one small file and
plays it back on the tactical map: players, capture points, garrisons, vehicles, kills and chat.
Server admins can also watch their own server live.

![A replay on the map of Smolensk](docs/images/map-en.webp)

Lamacast only watches and records: the game server receives read-only commands and nothing else.
It is an unofficial fan project, not affiliated with or endorsed by Team17.

## Watch a match

You need a recording, a file ending in `.lcast`. Ask the admins of the server you played on.
To have a look first, download `example-foy.lcast` from [Releases](https://github.com/AGLamake/Lamacast/releases).

1. Open [cast.lamake.ru](https://cast.lamake.ru/). There is nothing to install.
2. Drop the file on the page or choose it. It is read in your browser and is not uploaded.
3. Press play, or drag the slider to any moment. Marks above it show the kills and score changes.

| Key | Does |
|---|---|
| Tab | scoreboard |
| H | only the map |
| F | full screen |
| ← → | 10 seconds back or forward |

More in [Watch a match](docs/players.md).

Click a player to see their role, kills and deaths, and to follow them. "Download log" saves the whole
match as a text file.

![The scoreboard of the same moment](docs/images/board-en.webp)

## Watch and record your server

The desktop app is for admins: it needs access to the server. It runs on Windows.

1. Download `LamacastApp-win-Setup.exe` from [Releases](https://github.com/AGLamake/Lamacast/releases) and run it.
   The installer is not signed yet, so Windows may warn you: press "More info", then "Run anyway".
2. Press "Add server" and choose the connection:
   - **RCON**: the address and RCON port, such as `203.0.113.5:7779`, and the RCON password. All three
     are in the panel of your hosting.
   - **CRCON**: the address of your CRCON, such as `https://crcon.example`, and an API token. A user
     with view-only permissions is enough, so the RCON password stays with you.
3. Press "Connect" to see the match live, and "Record" to save it. "Open folder" shows the recordings.

Step by step, with the CRCON user and token: [Connect your server](docs/admins.md).

To show the kill feed or a minimap on a stream: [Overlays for OBS](docs/streamers.md).

A live view shows both teams in real time, so keep it to admins who are not playing. Recordings hold
player IDs and the whole chat: think of that before you share them.

A community can also record matches from Discord with the bot, see below.

## What the map guesses

The server does not report everything, so some things are worked out from the players:

- **garrisons and outposts** from where players appear;
- **vehicles** from squad mates who share a position;
- **the active point of a row** from who stood on it when it was taken. Until then all three possible
  points are shown pale.

These can be wrong now and then.

## What is in the repository

- `lamacast/` — Python core: data model, game catalog, RCON source, match analysis and the
  `.lcast` recording format, Discord bot.
- `tools/` — standalone helpers, such as the RCON data collector.
- `web/` — web interface (React, TypeScript, Tailwind), see its [README](web/README.md).
- `tests/` — tests for the core.

How the parts fit together and where to add a source or a panel: [Architecture](docs/architecture.md).
Formats: [`.lcast` recordings](docs/lcast.md) and [the WebSocket stream](docs/protocol.md).

## Development

Python 3.12 and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run pytest
uv run ruff check . && uv run mypy
```

Record a match from a server you can reach over RCON (reading commands only), convert
`.jsonl` recordings of the old pygame prototype and write the full match log of a recording as a text file
(the same line format as HLL Log Utilities; the viewer has a "Download log" button too):

```bash
export LAMACAST_RCON_PASSWORD=...        # or you will be asked
uv run lamacast record --host 203.0.113.5 --port 7779
export LAMACAST_CRCON_TOKEN=...          # or through CRCON, with a view-only token
uv run lamacast record --crcon https://crcon.example
uv run lamacast convert recordings/ -o converted/
uv run lamacast export-log match.lcast --utc-offset 3   # times in UTC+3
```

Stream a server or a recording over WebSocket to the viewer and other clients; it listens on
this computer only, see [docs/protocol.md](docs/protocol.md):

```bash
uv run lamacast serve --host 203.0.113.5 --port 7779
uv run lamacast serve --replay match.lcast
```

Run a Discord bot that records matches for a community. Someone with the Manage Server
permission types `/record` and fills in the server's address, RCON port and password in a form
only they see; the bot posts the `.lcast` file in the same channel when the match is over.
Create an application in the [Discord developer portal](https://discord.com/developers/applications)
and invite it with the scopes `bot` and `applications.commands` and the permissions View Channels,
Send Messages, Send Messages in Threads and Attach Files:

```bash
uv sync --extra bot
export LAMACAST_DISCORD_TOKEN=...        # or you will be asked
uv run lamacast bot -o recordings/ --link-base https://files.example/recordings
```

Recordings hold player IDs and the whole chat, so choose the channel with that in mind. A file
too large for Discord is posted as a link, if `--link-base` says where the folder is published
(any web server will do); otherwise it stays in the folder. Servers in the bot's own network are
refused without `--allow-local`.

The desktop app shows the viewer in a window (on Windows it needs Microsoft Edge WebView2).
Build the UI once, then start `lamacast-app` from `.venv/Scripts` with a double click, or watch
and record a server; closing the window finishes the recording. Data, recordings and the log
are kept in `%LocalAppData%\Lamacast` (`~/.local/share/lamacast` elsewhere):

```bash
cd web && npm ci && npm run build && cd ..
uv run lamacast-app
uv run lamacast-app --host 203.0.113.5 --port 7779   # password as for record
```

Build the Windows app as a folder in `build/dist/Lamacast` and try it as a clean system would:

```bash
cd web && npm ci && npm run build && cd ..
uv sync --group build
uv run pyinstaller packaging/lamacast.spec --distpath build/dist --workpath build/work
powershell -File packaging/smoke.ps1
powershell -File packaging/pack.ps1 -Version 0.1.0   # Velopack: needs the .NET SDK and `dotnet tool install -g vpk`
```

A tag such as `v0.1.0` (the version in `pyproject.toml` and `lamacast/__init__.py`) makes the
Release workflow build, test and publish the release: `LamacastApp-win-Setup.exe` installs into
the user's profile without admin rights (and WebView2 if it is missing), a portable zip runs from
any folder. The installed app downloads newer releases in the background and puts them in place
when its window is closed; `LAMACAST_UPDATES` points it at a folder of releases to try one first.

## Contributing

Bug reports, ideas and pull requests are welcome, see [CONTRIBUTING.md](CONTRIBUTING.md). Report
security problems [privately](SECURITY.md).

## License

MIT, see [LICENSE](LICENSE). Third-party notices are in [NOTICE](NOTICE).
