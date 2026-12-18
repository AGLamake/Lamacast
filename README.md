# Lamacast

Live map and match replays for Hell Let Loose. Lamacast only watches and records: the game
server receives read-only RCON commands and nothing else.

> Work in progress. The Python core is taking shape; the current usable viewer is the
> pygame prototype in `prototype/`.

## What is here

- `lamacast/` — Python core: data model, game catalog, RCON source, match analysis and the
  `.lcast` recording format.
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

Record a match from a server you can reach over RCON (reading commands only), and convert
recordings of the old prototype:

```bash
export LAMACAST_RCON_PASSWORD=...        # or you will be asked
uv run lamacast record --host 203.0.113.5 --port 7779
uv run lamacast convert recordings/ -o converted/
```

## License

MIT, see [LICENSE](LICENSE). Third-party notices are in [NOTICE](NOTICE).
