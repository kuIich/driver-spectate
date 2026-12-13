# Driver Spectator

Host a private Assetto Corsa mirror from a driver's Windows PC. The CSP app reads the local game's car state into a named memory mapping. The desktop app reads that mapping and serves a Content Manager compatible server. Anyone with the invite, the required content and the optional password can join in their own game. The driver needs no access to the race server.

## Required ports

The **driver hosting the session** needs to allow these incoming connections on the PC running `DriverSpectator.exe`. Teammates joining as spectators and the community race server need no additional inbound ports.

| Default port | Protocol | Used for |
| --- | --- | --- |
| 9750 | TCP | Game connection, password check and session events |
| 9750 | UDP | Live car positions and connection checks |
| 9830 | TCP | Content Manager server information and join link |

If you change **Game port** in the app, use the new number for both TCP and UDP. If you change **HTTP port**, use the new number for TCP and copy a fresh join link.

### Windows Firewall

On the driver's PC, press **Win + R**, enter `wf.msc` and open **Inbound Rules → New Rule**. Choose **Port** and create two rules using **Specific local ports**.

1. Select **TCP** and enter `9750,9830`.
2. Repeat for **UDP** and enter `9750`.

For each rule, select **Allow the connection**, select the network profile used for hosting and give the rule a descriptive name such as `Driver Spectator TCP` or `Driver Spectator UDP`. [Microsoft's Windows Firewall guide](https://learn.microsoft.com/en-us/windows/security/operating-system-security/network-security/windows-firewall/configure)

### Router and invite address

| How your teammate connects | What to enter in **Address for teammates** | Router port forwarding |
| --- | --- | --- |
| Same home network | Driver PC's LAN IPv4 address, e.g. `192.168.1.50` | None |
| Shared VPN with peer connectivity | Driver PC's VPN IPv4 address | None |
| Directly over the internet | Driver's public IPv4 address or a hostname pointing to it | Forward all three entries above to the driver PC's LAN IPv4 address |

For direct internet hosting, keep external and internal port numbers the same. If your router offers **Both** or **TCP/UDP**, use it for `9750` and select **TCP** for `9830`. If your ISP uses carrier-grade NAT (CGNAT), use a shared VPN or ask the ISP for a reachable public IPv4 address.

### Check the connection

After **Start hosting** shows the track and driver count, open `http://127.0.0.1:9830/INFO` on the driver's PC. Your teammate can then open the same URL with `127.0.0.1` replaced by the invite address. For a direct internet test, the teammate should be outside your home network.

If the teammate sees the server details, TCP `9830` is reachable. If joining fails or cars do not move, check **both TCP and UDP on 9750**. Joining through Content Manager and seeing live cars verifies the game connection.

## Hosting

1. Run `DriverSpectator.exe`. Select **Install CSP bridge…** and point it at the game folder containing `acs.exe`. This copies the two files in `apps/lua/DriverSpectator`. Enable Driver Spectator in Content Manager's Lua apps and start a driving session. The in-game window can stay closed.
2. Set a server name and optional session password. Use your LAN address on the same network, a shared VPN address, or your reachable public IPv4 address. The suggested address comes from Windows and can be changed. The app listens on all IPv4 interfaces after **Start hosting**.
3. Configure the [required ports](#required-ports) for your connection type.
4. Select **Start hosting**. Once the track and driver count appear, use **Copy join link**. Send the password separately. Hosting publishes the direct Content Manager endpoint and an invitation, without listing it on a central public directory.
5. The teammate opens the link on a PC with Content Manager, CSP and the track and cars installed. Select the driver in the spectator camera. If the chat client blocks custom links, add the host and HTTP port manually in Content Manager.
6. **Stop hosting** or close the app to release the ports. Use the link again after a session change. Remove the `apps/lua/DriverSpectator` folder to uninstall the bridge.

The password controls the game handshake. The ordinary AC discovery endpoints expose the track, car list and driver names. Use a dedicated session password because the game protocol sends it over the network in plaintext.

## Scope

Up to eight watchers and the first 64 car slots visible to the driver's game. Each watcher sees the available grid, including the host. The bridge targets 30 samples/s, bounded by the game's frame rate. Remote cars reflect the driver's interpolated view. Approximate session timing, locally observed laps since hosting began, and default weather are used. If the game feed stops for four seconds, the host closes the current mirror session. Replays are excluded: while the driver watches one, watchers stay connected and the cars pause until live data returns. The pause menu does not interrupt the feed.

The executable has been launched on Windows. The LuaJIT test uses simulated CSP car data with real Windows shared memory and TCP/UDP sockets. Live CSP behaviour, in-game camera alignment, and an internet teammate joining still need verification.

## Development

This repository is self-contained. `vendor/mirror.py` and `vendor/journal.py` are a snapshot of the RAC spectator protocol code from server-replay v0.2.1 (38b6d56). The desktop runtime uses the Python standard library. From this folder on Windows with Python 3.14 and Tk installed, run:

```powershell
python app.py
python -m pip install pyinstaller==6.22.3 lupa==2.8
python test_host.py
python -m PyInstaller --onefile --windowed --name DriverSpectator --paths vendor --add-data "apps:apps" --exclude-module numpy --exclude-module lupa app.py
```

The resulting `dist/DriverSpectator.exe` includes the CSP installer files. Only the host needs the app.
