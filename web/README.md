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
drawn only when something changed and the tab is visible. The map pictures are WebP in `public/maps/`,
made from PNG maps by `scripts/gen_map_images.py`; without a picture the map is
drawn on a plain background. Tab shows the scoreboard, H leaves only the map, F opens the map on the
whole screen, and the arrows step a replay by 10 seconds.

## Opening a recording

The page opens a `.lcast` file in two ways:

- pick a file or drop it on the page: it is read in the browser and nothing is uploaded;
- `?url=https://host/match.lcast`: the page downloads that address (http and https only, no cookies,
  no referrer). The host has to allow cross-origin requests.

`?demo` shows the demo map with moving players instead.

## Exporting a video

`src/video/` turns a part of a recording into a file: `film.ts` draws the match frame by frame with the
same renderer as the map, `encode.ts` packs the frames with WebCodecs and
[Mediabunny](https://mediabunny.dev/). It does not record the screen, so it runs faster than the match
and drops no frames. The result is H.264 in MP4, or WebM where the browser cannot write H.264.
The file is put together in memory, hence the limit of 10 minutes of video. WebCodecs needs https or
localhost. The encoder is a separate chunk, loaded on the first export.

## Following a stream

`lamacast serve` streams a live server or a recording over WebSocket ([protocol](../docs/protocol.md)),
and the page shows it with the same map, panels and scoreboard as a recording:

- `?live` connects to `/stream` on the server that served the page (the app window);
- `?stream=ws://127.0.0.1:7790/stream` connects to that address. From the dev server, start
  `lamacast serve ... --allow-origin http://localhost:5173`, or the server refuses the page.

A token goes into the fragment, `#token=...`: it never reaches a server log, and the page drops
it from the address bar once read. The map runs one update behind the latest, so players glide
between updates.

## Kill feed overlay

`?overlay=kills` together with `?live` or `?stream=` shows only the kill feed on a transparent page, for a
browser source in OBS: `?overlay=kills&stream=ws://127.0.0.1:7790/stream&lines=5&align=left`. It connects
again by itself, and it keeps `#token=` in the address, because OBS reloads the page from there.

| Parameter        | Usual              | Meaning                                                        |
| ---------------- | ------------------ | -------------------------------------------------------------- |
| `lines`          | 6                  | most kills shown, 1 to 30                                      |
| `seconds`        | 10                 | how long a kill stays; 0 keeps it until newer ones push it out |
| `size`           | 20                 | text size in pixels, 8 to 100                                  |
| `align`          | `right`            | `left` or `right`                                              |
| `weapon`         | `icon`             | `icon`, `name` or `both`                                       |
| `plate`          | 60                 | darkness of the plate under a line, 0 to 100                   |
| `allies`, `axis` | `4da3ff`, `ff6a5c` | colours of the sides, without `#`                              |
| `lang`           | the browser's      | `en` or `ru`, for the names of weapons                         |

## Minimap overlay

`?overlay=map` shows only the map on a transparent page, as large as the browser source. It connects and
keeps the token like the kill feed does.

A live stream has to be cut by the server, or the overlay shows a notice instead of the map:

- `lamacast serve ... --team-of PLAYER_ID`: the team of the streamer, without delay;
- `lamacast serve ... --public [MINUTES]`: both teams, 3 minutes late at least, for casters.

A recording (`lamacast serve --replay`) is shown as it is. Keep in mind that the minimap of your own team
on a broadcast is seen by the enemy who watches it: without a delay on the broadcast itself it helps them.

| Parameter        | Usual              | Meaning                                                                                                         |
| ---------------- | ------------------ | --------------------------------------------------------------------------------------------------------------- |
| `hide`           | nothing            | layers to leave out, separated by commas: `territory`, `points`, `players`, `garrisons`, `outposts`, `vehicles` |
| `opacity`        | 100                | how solid the map is, 10 to 100                                                                                 |
| `allies`, `axis` | `4da3ff`, `ff6a5c` | colours of the sides, without `#`                                                                               |
| `lang`           | the browser's      | `en` or `ru`, for the names of points                                                                           |

## Setting up an overlay

The button "OBS overlays" in the app, or `?setup` on the page, builds the link of an overlay: choose the
look and the size of the browser source, check the preview and copy. The preview is the overlay page
itself, with a made up match (`?overlay=...&sample`) or with the stream of the link. The stream is the one
of the app, or the address `lamacast serve` prints; start that with `--allow-origin` for the app's address.

A link from the app works until the app is closed, since its token is new on every start. It opens the
whole app to whoever can reach this computer's port with it, so keep it to yourself. The app sends
everything, so there is no minimap link for its own stream.

## In the desktop app

The app window opens the page with `?app#token=...`. The page then shows the saved servers and
the recordings of the app and talks to the core over the WebSocket `/control` (requests and their
replies, and a status on every change); the server watched comes through `/stream`, and recordings
are opened from `/recordings/`. Passwords are sent to the core when saved and never come back.
A server can be exported as a line of text sealed with a password, for a day, a week, a month or
without a limit, and imported in Lamacast on another computer.

## Publishing

The workflow `.github/workflows/pages.yml` builds the page on every push to `main` and
publishes it to GitHub Pages: at the root of the custom domain set there, or under `/<repository>/`
without one. It is off by default: switch Pages on in
the repository settings (Pages, source: GitHub Actions) and set the repository variable `PAGES` to
`true`.
