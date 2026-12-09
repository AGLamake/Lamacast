# Lamacast

Live map and match replays for Hell Let Loose. Observation and recording only: the server
receives read-only RCON commands.

The project is being rebuilt, see [docs/DESIGN.md](docs/DESIGN.md) (in Russian).

- `lamacast/` — Python core
- `web/` — web interface
- `tests/` — tests
- `prototype/` — the current pygame prototype, see its [README](prototype/README.md)

## Development

```bash
uv sync
uv run pytest
```

Code and commit conventions: [docs/CODE_STYLE.md](docs/CODE_STYLE.md).
