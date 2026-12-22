# Lamacast

Live map and match replays for Hell Let Loose. Lamacast only watches and records: the game
server receives read-only RCON commands and nothing else.

> Work in progress. The Python core is taking shape; the current usable viewer is the
> pygame prototype in `prototype/`.

## What is here

- `lamacast/` — Python core: data model, game catalog, RCON source, match analysis and the
  `.lcast` recording format, Discord bot.
- `tools/` — standalone helpers, such as the RCON data collector.
- `web/` — web interface (React, TypeScript, Tailwind), see its [README](web/README.md).
- `prototype/` — the pygame prototype, see its [README](prototype/README.md).
- `tests/` — tests for the core.

## Development

Python 3.12 and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run pytest
uv run ruff check . && uv run mypy
```

Record a match from a server you can reach over RCON (reading commands only), convert
recordings of the old prototype and write the full match log of a recording as a text file
(the same line format as HLL Log Utilities; the viewer has a "Download log" button too):

```bash
export LAMACAST_RCON_PASSWORD=...        # or you will be asked
uv run lamacast record --host 203.0.113.5 --port 7779
export LAMACAST_CRCON_TOKEN=...          # or through CRCON, with a view-only token
uv run lamacast record --crcon https://crcon.example:8010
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

## License

MIT, see [LICENSE](LICENSE). Third-party notices are in [NOTICE](NOTICE).
