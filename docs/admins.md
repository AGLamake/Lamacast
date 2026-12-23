# Connect your server

[Русский](admins.ru.md)

Lamacast shows a running match on the map and records it. It only reads from the server: it cannot kick,
change the map or send messages.

You need the Lamacast app on Windows, see [the README](../README.md#watch-and-record-your-server), and one
of two ways in:

| | RCON | CRCON |
|---|---|---|
| You need | the RCON password | a CRCON of your own, 11.6.0 or newer |
| What you hand over | full control of the server | a token that can only look |
| Setup | a minute | about ten minutes, once |

If you have CRCON, use it, above all when somebody else will be running Lamacast.

## Through RCON

1. Find the server address, the **RCON port** and the RCON password in the panel of your hosting. The RCON
   port is not the port players join on.
2. In Lamacast press "Add server", choose RCON and fill in:
   - Name: anything you like;
   - Address: address and RCON port with a colon between them, such as `203.0.113.5:7779`;
   - RCON password.
3. Press "Save", then "Connect".

The game barely protects RCON traffic, so do not connect from public Wi-Fi.

## Through CRCON

CRCON 12.0.0 does not work, because it sends broken player data. 12.0.1 fixed that.

### 1. Create a user

1. Open the address of your CRCON with `/admin` at the end and sign in as an administrator.
2. Next to **Users** press **Add**. Call the user `lamacast` and give it a long random password. You will
   not need the password again.
3. Press **Save and continue editing**.
4. Leave **Active** on. Leave **Staff status** and **Superuser status** off, and add no groups.
5. Under **User permissions** add these three and nothing else:
   - `Can view get_detailed_players endpoint`
   - `Can view the current gamestate`
   - `Can view recent logs (Live view)`
6. Press **Save**.

### 2. Create a token

1. Make up a random text of 32 to 64 letters and digits, best with a password manager, and keep it. This
   is the token: CRCON will not show it again.
2. In `/admin`, next to **Django API Keys**, press **Add**.
3. Choose the user `lamacast`, paste the token into **Api key** and write `Lamacast` in **Notes**.
4. Press **Save**. Do not open and save this key again later, or the token stops working.

### 3. Find the address

The address must be reachable from the computer with Lamacast. Which one to use depends on your CRCON:

| Your CRCON | Address for Lamacast |
|---|---|
| has its own domain and a valid certificate | `https://crcon.example` |
| is on this computer or in the same network | `http://192.168.1.10:8010` |
| is on a remote machine, without a domain | open an SSH tunnel, see below |

Port 8010 is plain `http`. CRCON also answers `https` on port 9010, but with a certificate it made itself,
and Lamacast does not accept those.

With several game servers each has its own address: 8010 for the first, 8011 for the second and so on,
unless you changed the ports.

**SSH tunnel.** Run this on the computer with Lamacast and leave the window open:

```
ssh -N -L 8010:127.0.0.1:8010 user@your-server
```

The address is then `http://127.0.0.1:8010`.

Do not use `http` straight over the internet: the token can be read on the way.

### 4. Check it

In PowerShell on the computer with Lamacast, with your address and token:

```
curl.exe -H "Authorization: Bearer YOUR_TOKEN" http://127.0.0.1:8010/api/get_gamestate
```

The answer should hold the name of the map and the score. If it does not, see the table below.

### 5. Connect

In Lamacast press "Add server", choose CRCON and fill in the name, the address with `http://` or `https://`,
and the token. Press "Save", then "Connect". Lamacast checks the version and all three permissions itself.

## Record

1. While the match is on the screen, press "Record".
2. The recording stops by itself when the match ends. "Stop recording" ends it sooner.
3. Press "Disconnect" to go back to the first screen. The recordings are listed there, and "Open folder"
   shows the files.

Send players the `.lcast` file and a link to [Watch a match](players.md).

## If it does not connect

| Message | What to do |
|---|---|
| Cannot connect to the server | Check the address and that the port is the RCON one. The server may be restarting |
| The server rejected the RCON password | Copy the password again from the panel of your hosting |
| An RCON address is host:port | Add the RCON port after a colon |
| A CRCON address starts with http:// or https:// | Add it in front of the address |
| Cannot reach CRCON | Open the address in a browser on the same computer. If it does not open, check the port, the firewall and the tunnel. If the browser warns about the certificate, use a tunnel or get a valid one |
| CRCON rejected the token, or 401 in the check | Create a new key, step 2 |
| The CRCON user lacks permissions, the CRCON token may not use…, or 403 in the check | Add the missing permission, step 1 |
| CRCON redirects to another address | Use the address the browser ends up on, often with `https` |
| CRCON is too old, or sends broken player data | Update CRCON |

If none of this helps, open an [issue](https://github.com/AGLamake/Lamacast/issues). The log is in
`%LocalAppData%\Lamacast\app.log`; look through it before you attach it.

## Keep it safe

- **A live view is an advantage in the game.** It shows both teams in real time, so give it only to admins
  who are not playing.
- **A token that can only look is still a secret.** It gives out positions, chat and player IDs. Make one
  user and one token per person; to take access away, delete the key in **Django API Keys**.
- **To share a connection** use "Export" in Lamacast. It makes a text locked with a password, and you choose
  how long it works. Send the password separately. Use it with CRCON: with RCON it holds the RCON password.
- **Recordings hold player IDs and the whole chat**, team and squad chat included. Decide who gets them.
