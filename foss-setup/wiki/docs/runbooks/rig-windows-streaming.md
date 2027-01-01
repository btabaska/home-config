# Game streaming to the Steam Deck (rig, Windows mode)

The rig's Windows side streams Steam games to the Steam Deck OLED with **Vibepollo** (an
Apollo/Sunshine fork) on the host, **Moonlight** on the Deck, and **MoonDeck** (Decky plugin) plus
**MoonDeck Buddy** (its host half) to launch and close games from the Deck's own library.
Built 2026-12-12 (`rig-win-10`). Files and rebuild: `foss-setup/configs/host/rig-windows/streaming/`.

What you get:

- **Headless.** Each stream renders on a Vibepollo virtual display shaped like the client. The desk
  monitor (Odyssey G95SC) is switched off for the whole session (`virtual_display_layout = exclusive`)
  and switched back on when the stream ends.
- **Handheld: 1280×800 @ 90 fps, HEVC, 80 Mbps.** MoonDeck links this profile to the Deck's
  internal screen.
- **Docked (TV): 3840×2160 @ 60 fps, HEVC, 150 Mbps.** Any display that is not the internal
  screen gets this profile, whatever resolution the Deck itself outputs.
- **Games open and close with the Deck.** Press MoonDeck's button on a game page; Buddy starts the
  game in Big Picture on the host. Exit the game on the Deck (Steam button → Exit game) and the
  host closes it within seconds.
- **The GPU belongs to the game.** While any stream runs, the AI lanes are unloaded and llama-swap
  is stopped, so nothing can reload a model mid-game. The retro-cable worker is paused.

## How it fits together

```
Steam Deck (Gaming Mode)                                 rig, Windows 11 (192.168.10.12)
 MoonDeck button on a game page
   ├─ Moonlight: stream "MoonDeckStream" ─────────────►  Vibepollo (service ApolloService, :47984/47989/48010)
   │   --resolution/--fps/--bitrate from the profile        1. global prep: gaming-mode.ps1 enter
   │                                                         (unload llama-swap lanes, stop llama-swap,
   │                                                          pause retro-cable worker)
   │                                                      2. virtual display at the client's mode,
   │                                                         Odyssey switched off (exclusive layout)
   │                                                      3. runs MoonDeckStream.exe (Buddy)
   └─ runner → Buddy :59999 "launch app <id>" ────────►  MoonDeck Buddy (task \rig\rig-moondeck-buddy)
                                                           → Steam Big Picture → the game
 Exit game on the Deck ───────────────────────────────►  stream ends → app undo: moondeck-cleanup.ps1
                                                           (close RunningAppID via Buddy, leave Big Picture)
                                                         → global undo: gaming-mode.ps1 leave
                                                           (unpause worker, start llama-swap)
                                                         → Odyssey switched back on
```

| what | where |
|---|---|
| Vibepollo 2.18.9 | `C:\Program Files\Apollo` (config `config\sunshine.conf`, `config\apps.json`, logs `config\logs\`), web UI `https://192.168.10.12:47990` (user `admin`, vault `apollo_windows.*`) |
| MoonDeck Buddy 1.11.0 | `C:\rig\streaming\MoonDeckBuddy\bin` (`settings.json`, `clients.json` = paired MoonDeck ids, logs `moondeckbuddy.log`, `moondeckstream.log`) |
| Gaming mode | `C:\rig\streaming\gaming-mode.ps1`, log `C:\rig\streaming\logs\gaming-mode.log`, marker `C:\rig\streaming\state\gaming.json` while a stream runs |
| Deck | Moonlight flatpak 6.1.0; MoonDeck 1.13.0, settings `~/.config/moondeck/settings.json` (host `DESKTOP-9TRFOI4`, id `2705A91C-2288-C30B-0100-E42C2EC8EEEC`); `~/.local/bin/stream-app.sh` for games outside Steam |

## Use it

- **Play:** open a game in the Deck's library, press the **MoonDeck** button (bottom right of the
  game page). The first launch after the host has been idle takes ~30 s.
- **Stop:** quit the game, or Steam button → **Exit game**. Both close the game on the host.
- **Docked:** the same button. MoonDeck sees an external display and streams 4K60 at 150 Mbps.
- **Plain Moonlight** (Desktop, Steam Big Picture) still works and gets the same virtual display,
  gaming mode and monitor switching. Quit from Moonlight's menu, or the session stays paused
  (below).

## Games outside Steam (GTA VI through LarpCity)

MoonDeck only launches games in the rig's Steam library. Its GameStream-app sync would cover other
Vibepollo apps, but it needs Moonlight 6.2 and flathub still ships 6.1 (2026-12-27). So a game
outside Steam gets its own Vibepollo app and a plain shortcut in the Deck's library:

- **Host:** the Vibepollo app runs a script that starts the game and waits for it. `GTA VI` runs
  `C:\rig\streaming\gta6.ps1`, which calls LarpCity's `D:\games\LarpCity\Larp\bin\launch.ps1`
  directly. `series-x.cmd` ends in `pause` and would hold the stream open. The app's elevated
  prep command (`gta6.ps1 -CloseLeftover`) first closes a `larp.exe` left over from a desk
  session. Unelevated, it could not end one. It also deletes a stale `cache\safe-mode.marker`.
  A forced close leaves that marker behind, and the next start then waits on a **LARP crash
  recovery** dialog that no controller can answer (a black screen on the Deck). Deleting it is
  the dialog's own default, "start normally". The game renders at the size in its own
  `data\*\settings.ini`, and the first stream saved 1280×800 there. So `gta6.ps1` passes the
  client's size (`SUNSHINE_CLIENT_WIDTH/HEIGHT`, else the virtual display's) in
  `RIG_STREAM_RESOLUTION`, and the Larp folder's `user.ps1` (repo `streaming/larp-user.ps1`)
  turns it into `LARP_RESOLUTION` plus `LARP_DISPLAY_MODE=borderless`. `launch.ps1` clears
  inherited `LARP_*` variables, and a desk start is untouched. The app has `terminate-on-pause`, so the game
  closes when Moonlight drops (Steam's Exit game kills Moonlight). That includes the Deck sleeping
  or losing Wi-Fi mid-game, so save before you put it down. Gaming mode and the virtual display
  apply as for any stream.
- **Deck:** a non-Steam shortcut runs `~/.local/bin/stream-app.sh "<app name>"`
  (repo `streaming/deck/stream-app.sh`). It streams 3840×2160 @ 60, 80 Mbps when anything is on
  DP-1 (the dock), else 1280×800 @ 60, 80 Mbps, HEVC, fullscreen, `--quit-after`,
  `--no-multi-controller` (every pad, the Deck's own and a Steam Controller when docked, is player 1). Log:
  `~/.local/state/stream-app.log` (last run only). Moonlight does not exit when a stream ends (it
  stays on its window or a "connection closed" dialog), so Steam kept the shortcut "running" and the
  next Play hung on *Launching*. The script closes Moonlight once its log shows `Cleaning up platform`.
  A stuck tile: `SteamClient.Apps.TerminateApp(<gameid>, false)` through CEF, or restart Steam. The shortcut **Grand Theft Auto VI**
  (appid 3393671751) was added through Steam's CEF (`SteamClient.Apps.AddShortcut`, then
  `SetShortcutExe` / `SetShortcutLaunchOptions`). Set artwork with the SteamGridDB plugin.
- **Picture:** the shortcut's Steam *Game Resolution* must be **3840x2160**
  (`SteamClient.Apps.SetAppResolutionOverride(3393671751, "3840x2160")`, set 2026-12-27; saved as
  `ResolutionOverride2` in `localconfig.vdf`). On "Default", Steam gave Moonlight a 1280×720 window
  when docked, and on "Native" a 1920×1080 one (Steam's menu size). Either squeezed the 4K stream (low-res and jagged). The Deck itself outputs 3840×2160 @ 60 to the LG. Steam's own menus draw at 1080p, which is normal.
  The game's settings (`D:\games\LarpCity\Larp\data\7952987A\settings.ini`, F10 in game; backups beside it)
  are DLSS Quality (it loads in a stream session; refused only without a display), `sync_interval = 1` (the
  game's 2 can lock 30 fps), motion blur off, Reflex on, 60 fps cap. The NVIDIA shader heap is 2048 MiB
  (`larp.exe nv-profile`). Native 4K with the game's own TAA ran at about 36 to 40 fps. The open world
  holds about 30 fps however light the GPU load (0.6 ms a frame waiting on the GPU, Reflex sleeping before
  ticks). The limit is the title's own CPU work under LarpCity, like the console's 30 fps target. FSR
  frame generation 2x was tried: it cost GPU time (26 fps base, 9.4 ms waiting on the GPU). The operator chose
  a **locked 30 with motion blur**: `options.ini` `frame_rate = 30`, the title's own `sync_interval` (2) and
  motion blur, frame generation off, DLSS Quality kept for headroom.
  A bottom-left "Preset K / DLSS version / AppID" box is NVIDIA's DLSS debug indicator:
  `HKLM\SOFTWARE\NVIDIA Corporation\Global\NGXCore\ShowDlssIndicator` = 0 (was 1024; read at game start).
- **Play:** press Play on the shortcut. **Stop:** quit to the desktop in the game, or Steam button →
  Exit game.
- **Bitrate:** docked is 80 Mbps, not MoonDeck's 150 (a 150 trial over TV-spot Wi-Fi, 2026-12-27,
  was set back to 80 by the operator on 2026-12-28). At the first spot (Wi-Fi −74 dBm) 150 Mbps
  dropped frames every second (a black screen waiting on keyframes). **Use Wi-Fi from the TV spot:**
  at −65 dBm on 6 GHz (U6-Enterprise), 80 Mbps ran 7+ minutes of 4K with zero losses (2026-12-27).
  The dock's Ethernet is no help: its ASIX AX88179A links at 100 Mbps with two different cables on
  three switch ports (USB side is USB 3; switch side auto-negotiates; so the dock's port is the fault),
  and a second dock tried has a 10/100-only Realtek RTL8152. On the USW-Lite-8-PoE only port 8 is on
  Trusted; ports 5–7 are Default, so a cable there lands the Deck on 192.168.1.x.
- **Hitching every 5 minutes on Wi-Fi = the Deck's background scan** (2027-01-01). NetworkManager
  runs wpa_supplicant with `bgscan simple:30:-65:300`: a full 2.4/5/6 GHz scan every 5 min (every 30 s
  below −65 dBm) that spends ~6 s off-channel. Each one showed as 70–185 ms ping spikes, a ~4 s stall
  in the stream (Moonlight log: `Audio packet queue overflow`) and no losses or recovery requests, so
  Vibepollo's loss counters stay at zero. Proven with `iw event -t` (scan 12:27:56.7 → 12:28:03.1)
  against a 20/s ping and the stall in the Moonlight log. Fix in `stream-app.sh`: it locks the Wi-Fi
  profile to the current BSSID for the stream (`nmcli connection modify --temporary … 802-11-wireless.bssid`,
  which makes NetworkManager leave bgscan out) and reconnects (~5 s), then unlocks and reconnects
  at the end. Its log says `wifi: … locked to …` or `wifi: lock failed`. Also after a router
  restart the Deck can land on 5 GHz and stay there (it doesn't switch bands on its own): reboot the Deck.
- **Another game:** add a Vibepollo app whose command waits for the game, then a Deck shortcut
  with that app's name as the launch option.

## Operate

- **Is a stream running?** `foss-setup/verification/bin/rig-streaming.sh` (needs `VIBEPOLLO_WEB_*`;
  the mini has them) prints `streaming|idle|unknown`. Or the web UI's dashboard.
- **End a stuck or paused session:** web UI → Applications → close, or
  `POST /api/apps/close` (logged in). That runs the undo commands, so the monitor and AI come back.
- **Pair a new Moonlight client:** start pairing in the client, then web UI → PIN. A new client
  only gets *list + view*; give it **Launch applications** (and input) under Clients, or Moonlight
  gets `403 … lacks the "Launch applications" permission`.
- **Pair MoonDeck with Buddy:** MoonDeck's pairing dialog shows a PIN that Buddy asks for in a tray
  dialog on the rig's console. Without a console: add the Deck's MoonDeck `clientId` (from
  `~/.config/moondeck/settings.json`) to Buddy's `clients.json` (a JSON array) and restart the
  task. `pairingState/<id>` on :59999 then says `Paired`.
- **Restart Buddy:** `Stop-Process -Name MoonDeckBuddy; Start-ScheduledTask -TaskPath \rig\ -TaskName rig-moondeck-buddy`
  (it must run in the console session, so never start it from an ssh shell directly).
- **Restart Vibepollo:** `Restart-Service ApolloService`. Change config: edit the repo copy, copy it to
  `C:\rig\streaming\`, stop the service, copy into `config\`, start it. Vibepollo adds its built-in
  *Remote Input* / *Remote Monitor* apps to `apps.json` by itself (the repo copy has them).
- **Change a stream profile:** MoonDeck → Host settings → Resolution on the Deck. The handheld entry
  is linked to the display `Internal screen (100x160 mm)`; the 4K entry is the selected custom one.

## Monitoring

In `checks.d/rig-windows.yaml` (all `rig_mode: windows`):

- `rig-win-stream-serverinfo` — Vibepollo answers GameStream `/serverinfo` and its virtual display
  driver is ready.
- `rig-win-moondeck-buddy` — Buddy's API answers on :59999. Red after a reboot until someone logs
  on (see Gotchas).
- The AI-lane checks (`rig-win-gateway`, `rig-win-strata-e2e`, `rig-win-q4u-e2e`,
  `rig-win-whisperx-e2e`, `otaku-e2e`) carry `skip_while_streaming: true`: the runner asks
  `bin/rig-streaming.sh` once per run and reports them **skipped** while a stream runs. With no
  stream they run as usual, so a gaming mode that never ended (llama-swap still stopped) fails
  `rig-win-gateway`.

## Gotchas

- **The desk monitor drops off after a few minutes of streaming.** With no signal the G95SC goes into
  deep standby and disappears from Windows, so when the stream ends Vibepollo has nothing to switch
  back on. Press the monitor's power button and the 5120×1440 desktop returns. Expected, not a fault.
  Streaming does not need it: the virtual display works with the monitor off or unplugged.
- **A paused session holds everything.** If Moonlight disconnects without quitting (Deck sleeps,
  Wi-Fi drops, Moonlight killed), the app keeps running: virtual display, monitor off, AI stopped.
  Reconnect and quit, or close the app from the web UI.
- **MoonDeck's own "close app on host on exit" does not work with Exit game** (MoonDeck 1.13 and
  upstream as of 2026-12-12): the runner's close request to Buddy is cancelled before it is sent
  (`Failed to close app on host`). That is why `MoonDeckStream` has a host-side undo,
  `moondeck-cleanup.ps1`, which closes Steam's `RunningAppID` through Buddy. Keep it.
- **After a reboot nobody is logged on**, so Buddy and Steam are not running and MoonDeck cannot
  start a game. Sign in once at the console (streaming the sign-in screen over Moonlight Desktop
  is untested). Windows auto-logon is not set (it would store the password).
- **Unauthenticated `/serverinfo` always says `SUNSHINE_SERVER_FREE`**, even mid-stream. Use the web
  API's `current_app` (that is what `rig-streaming.sh` does).
- **The Deck knows two hosts at 192.168.10.12**: `cachyos` (Apollo on CachyOS) and `DESKTOP-9TRFOI4`
  (Windows). Each OS has its own pairing; MoonDeck's current host is the Windows one. After booting
  CachyOS, pick `cachyos` in MoonDeck's host list.
- **Moonlight CLI pairing from ssh:** run `flatpak run com.moonlight_stream.Moonlight pair
  192.168.10.12 --pin NNNN` in the foreground with `DISPLAY=:0` (a detached or `offscreen` run dies
  silently), wait until its log shows `phrase=getservercert`, then submit the PIN. A PIN sent earlier
  lands on nothing (`{"status":false}`). Paired = the host's `srvcert` in `Moonlight.conf` is not
  `@ByteArray()`.
- **Strata, q4u and WhisperX are unavailable while you play.** Hermes, otaku and LiteLLM text calls
  fail until the stream ends; then llama-swap starts again and lanes load on the next request.

## Rebuild

`configs/host/rig-windows/streaming/install-streaming.ps1`, run elevated as the console user from a
copy of that folder: installs the pinned, sha256-checked Vibepollo and Buddy, applies the config,
registers the Buddy task and firewall rule. Then set the web login (`sunshine.exe --creds admin
<vault apollo_windows.web_password>` with the service stopped), pair Moonlight, seed Buddy's
`clients.json`, and add the host in MoonDeck (profiles above).
