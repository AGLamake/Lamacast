# Contributing

Bug reports, ideas and pull requests are welcome, in English or Russian.

## Report a bug or suggest something

Open an [issue](https://github.com/AGLamake/Lamacast/issues/new/choose) and pick a template. For a
security problem follow [SECURITY.md](SECURITY.md) instead.

Before you attach a recording or a log, remember what is inside: a `.lcast` file holds player IDs and the
whole chat. Never post RCON passwords or CRCON tokens.

## Change the code

For anything bigger than a small fix, open an issue first, so that we agree on the idea before you spend
time on it.

You need Python 3.12 with [uv](https://docs.astral.sh/uv/) and Node 22 or newer.

```bash
uv sync
cd web && npm ci && cd ..
```

[Architecture](docs/architecture.md) shows how the parts fit together and where to add a source, a panel or an
event.

Run the same checks as CI before you open a pull request:

```bash
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest -q
cd web && npm run lint && npm run format && npm test && npm run build
```

What we look for:

- **Lamacast only reads.** It never sends the game server a command that changes anything. Pull requests
  that add one will not be merged.
- **Short functions with clear names.** Comments say why, not what. Docstrings take a sentence or two.
- **Tests** for new behaviour and for fixed bugs.
- **Both languages.** Interface texts go into `web/src/i18n/en.json` and `ru.json`. If you do not speak one
  of them, say so in the pull request and we will help.
- **The same analysis on both sides.** Some modules exist in Python and in TypeScript
  (`lamacast/analysis/` and `web/src/analysis/`); change them together.
- **Commits** are short, in English: `fix(web): keep the chat at the newest line`.

By contributing you agree that your work is published under the [MIT License](LICENSE).
