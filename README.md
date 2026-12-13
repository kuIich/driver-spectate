# Driver Spectator

Host a private Assetto Corsa mirror from a driver's Windows PC. The CSP app reads the local game's car state into a named memory mapping. The desktop app reads that mapping and serves a Content Manager compatible server. Anyone with the invite, the required content and the optional password can join in their own game. The driver needs no access to the race server.

## Hosting

1. Run `DriverSpectator.exe`. Select **Install CSP bridge…** and point it at the game folder containing `acs.exe`. This copies the two files in `apps/lua/DriverSpectator`. Enable Driver Spectator in Content Manager's Lua apps and start a driving session. The in-game window can stay closed.
2. Set a server name and optional session password. Use your LAN address on the same network, a shared VPN address, or your reachable public IPv4 address. The suggested address comes from Windows and can be changed. The app listens on all IPv4 interfaces after **Start hosting**.
3. Allow incoming TCP and UDP 9750 for game traffic and TCP 9830 for HTTP on the driver's PC. For public internet hosting, forward those ports to the PC. Use the same external and internal numbers. If your provider uses carrier-grade NAT, a shared VPN with peer connectivity can supply the address instead. Both ports are editable.
4. Select **Start hosting**. Once the track and driver count appear, use **Copy join link**. Send the password separately. Hosting publishes the direct Content Manager endpoint and an invitation, without listing it on a central public directory.
5. The teammate opens the link on a PC with Content Manager, CSP and the track and cars installed. Select the driver in the spectator camera. If the chat client blocks custom links, add the host and HTTP port manually in Content Manager.
6. **Stop hosting** or close the app to release the ports. Use the link again after a session change. Remove the `apps/lua/DriverSpectator` folder to uninstall the bridge.

The password controls the game handshake. The ordinary AC discovery endpoints expose the track, car list and driver names. Use a dedicated session password because the game protocol sends it over the network in plaintext.

## Scope

Up to eight watchers and the first 64 car slots visible to the driver's game. Each watcher sees the available grid, including the host. The bridge targets 30 samples/s, bounded by the game's frame rate. Remote cars reflect the driver's interpolated view. Approximate session timing, locally observed laps since hosting began, and default weather are used. If the game feed stops for four seconds, the host closes the current mirror session. Replays are excluded.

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
