# Overlays for OBS

[Русский](streamers.ru.md)

Lamacast can put two things on your stream: the kill feed and a minimap. Both have a transparent
background and are added to OBS as a browser source.

## What you need

- OBS Studio and the Lamacast app on the same Windows computer.
- A connection to the server, see [Connect your server](admins.md). If you are not its admin, ask one to
  send you an exported connection, best through CRCON: with RCON it holds the RCON password.

**If you play while you stream**, do not open the live view: it shows the enemy. Use a stream of your own
team for both overlays, see [Minimap](#minimap).

## Kill feed

1. In Lamacast press "Connect" next to the server. For another server later, do this again.
2. Press "OBS overlays" at the top and choose "Kill feed".
3. Set the number of lines, the text size and the colours. The preview shows a sample match.
4. Press "Copy".

![The kill feed on the setup screen](images/overlay-kills-en.webp)

5. In OBS, under **Sources**, press **+** and choose **Browser**. Give it a name and press OK.
6. Fill in the window that opens and press OK:

| Field | Value |
|---|---|
| URL | the link you copied |
| Width | the width from Lamacast, usually 600 |
| Height | the height from Lamacast, usually 300 |

7. Drag the source to its place. To make it larger, change the size in Lamacast and copy the link again:
   stretching it in OBS blurs the text.

The feed stays empty until somebody is killed.

**The link works until you close Lamacast.** After the next start copy it again and paste it into the
**URL** of the same source. Do not show or send it to anyone: it gives access to the app.

## Minimap

The app sends both teams, so the minimap does not draw a live match from it. It needs a separate stream,
which for now is started from the command line. Get Lamacast from source first, see
[Development](../README.md#development).

1. Start the Lamacast app and leave it open: the overlay page comes from it.
2. Open PowerShell in the folder with the source and start the stream that suits you.

   You play, and viewers should see only your team. `PLAYER_ID` is your player ID, on Steam the 17 digits
   of your SteamID64:

   ```
   uv run lamacast serve --crcon https://crcon.example --team-of PLAYER_ID --listen-port 7791 --allow-origin http://127.0.0.1:7790
   ```

   You cast a match and do not play. Both teams are shown, 5 minutes late and without garrisons and outposts:

   ```
   uv run lamacast serve --crcon https://crcon.example --public 5 --listen-port 7791 --allow-origin http://127.0.0.1:7790
   ```

   With RCON write `--host 203.0.113.5 --port 7779` instead of `--crcon https://crcon.example`. Lamacast
   asks for the token or the password. Leave the window open.
3. In the app press "OBS overlays" and choose "Minimap".
4. Type `ws://127.0.0.1:7791/stream` into "Stream" and press Enter.
5. Choose what to show, then press "Copy".

![The minimap on the setup screen](images/overlay-minimap-en.webp)

6. Add a **Browser** source to OBS as for the kill feed. The usual size is 600 by 600.

This link has no token, so it still works after a restart, as long as the app and the stream are running
on the same ports.

For a kill feed without the live view, choose "Kill feed" with the same address in "Stream".

**The enemy may be watching you.** The minimap of your team shows where it is right now. Set a delay in
OBS: Settings, **Advanced**, **Stream Delay**.

## If something is wrong

| What you see | What to do |
|---|---|
| The kill feed is empty | Check that Lamacast is connected to the server. If it was restarted, copy the link again |
| The minimap says it does not draw the stream | The stream sends everything: start it with `--team-of` or `--public` |
| "The stream does not answer" on the setup screen | Connect to the server in the app, or check that the PowerShell window is open and the address is right |
| The stream runs, but still does not answer | The address after `--allow-origin` must be the one the setup screen shows at the bottom |
| "cannot listen on" in PowerShell | The port is taken: change 7791 both in the command and in the address |
| No players on the map with `--team-of` | You have to be on the server and in a team; check the player ID |
| Nothing for the first minutes with `--public` | This is the delay, wait for it to pass |
| The old picture stays | In the properties of the source press **Refresh cache of current page** |
