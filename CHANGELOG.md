# Changelog

Notable changes in each release. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.1] - 2026-12-24

### Fixed

- The active point of a row is found by playing out the two-minute capture on each of its points, so a crowd on
  another point no longer misleads it. Points that stay full without a capture are ruled out.
- In Offensive only the players inside the circle count, and a capture takes a minute.

## [0.1.0] - 2026-12-24

The first release.

### Added

- Replays of `.lcast` recordings in the browser: tactical map, players, capture points, territory, kills,
  chat and a scoreboard.
- Export of a part of a match as a video, made in the browser.
- Garrisons, outposts, vehicles and active capture points, worked out from the movements of players.
- Desktop app for Windows: saved servers, live view, recording, updates.
- Connections over RCON and CRCON, with read-only commands.
- Command line: record, convert, stream a match and export its log as text.
- Discord bot that records matches for a community.
- English and Russian interface, with the names used in the game.
- Kill feed and minimap overlays for OBS, with a screen that builds their links.
