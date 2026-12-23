# Security

## Report a vulnerability

Please do not open a public issue. Use the private
[report form](https://github.com/AGLamake/Lamacast/security/advisories/new) (the Security tab, "Report a
vulnerability"). Only the maintainer sees it.

Say which version you use, what an attacker can do and how to repeat it. Leave out real passwords, tokens
and server addresses. You can expect a first answer within a week. Once a fix is released, we publish the
details and credit you, if you like.

## Supported versions

Only the latest release gets fixes.

## What matters most

- RCON passwords and CRCON tokens leaking from the app, the bot, logs or exported connections.
- Access to a live stream or to the app's local server without permission.
- A recording or a link that runs code or reads files on the viewer's computer.
- Any way to make Lamacast send a command that changes something on the game server.

Problems in the game itself or in its RCON belong to the developers of Hell Let Loose, and problems in
CRCON to [its project](https://github.com/MarechJ/hll_rcon_tool).

If you think a password has leaked, change it in the panel of your hosting first.
