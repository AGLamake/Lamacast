# Lamacast

Live map and match replays for Hell Let Loose. Lamacast only watches and records: the game
server receives read-only RCON commands and nothing else.

> Work in progress. The Python core is taking shape; the current usable viewer is the
> pygame prototype in `prototype/`.

## What is here

- `lamacast/` — Python core: data model, game catalog, RCON source, match analysis and the
  `.lcast` recording format.
- `tools/` — standalone helpers, such as the RCON data collector.
- `web/` — web interface (not started yet).
- `prototype/` — the pygame prototype, see its [README](prototype/README.md).
- `tests/` — tests for the core.

## Development

Python 3.12 and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run pytest
uv run ruff check . && uv run mypy
```

Recordings of old prototype matches can be turned into `.lcast` files:

```bash
uv run python -m lamacast.recording.convert recordings/*.jsonl -o converted/
```

## License

MIT, see [LICENSE](LICENSE). Third-party notices are in [NOTICE](NOTICE).
