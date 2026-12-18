# Lamacast web

Web interface: React 19, TypeScript, Vite, Tailwind CSS 4, i18next (English and Russian).
Node 22 or newer.

```bash
npm install
npm run dev      # development server
npm test         # unit tests
npm run lint     # eslint
npm run format   # prettier check
npm run build    # type check and production build into dist/
```

Texts live in `src/i18n/en.json` and `src/i18n/ru.json`; a test keeps both files in step.

## Recordings

`src/recording/` reads `.lcast` files in the browser (`RecordingReader.open(file)`): it finds
the blocks from their headers, so seeking unpacks one chunk, not the file. It is tested against
the same files and expected streams as the Python reader, in `tests/fixtures/lcast/`
(regenerate with `scripts/gen_lcast_fixtures.py` only when the format changes).

## Map

`src/map/` draws the tactical map on a Canvas 2D: picture, grid, capture points and player
markers, with zoom, drag and a centre button. Camera and drawing live outside React; a frame is
drawn only when something changed and the tab is visible. `npm run dev` also serves the map
pictures of the prototype from `/maps/`; without a picture the map is drawn on a plain background.
