<p align="center"><img src="assets/dopex-wordmark.svg" alt="DOPEX" height="90"></p>

<h1 align="center"><a href="https://dopex.lovable.app/download">⬇ Download Dopex for Windows</a></h1>

<p align="center">Windows 10/11. One file, nothing else to install. 10 minutes free on every PC, then a lifetime code for 200 EGP.</p>

**Install in 3 steps**

1. Tap the big **Download Dopex for Windows** link above. You get `dopex.exe`.
2. Open `dopex.exe`.
3. If Windows says **"Windows protected your PC"**, click **More info**, then **Run anyway**. (The app is new and not yet widely known to Windows. You can check the file hash on the [Releases page](https://github.com/ybgh9hc8hm-source/dopex/releases/latest).)

> The green **Code** button and **Download ZIP** are **not** the app. They only give you this page's docs. Use the download link above.

The site is [dopex.lovable.app](https://dopex.lovable.app/) in Arabic, with English at [/en](https://dopex.lovable.app/en).

---
**Control your Windows PC through your own Instinct.** Pair the PC by QR and press **Allow** on it; after that your Instinct runs commands on the PC for you. (The controller is a plain Python script, so any agent that can run it can drive Dopex the same way.)

![Dopex](docs/4-main.png)

What it actually does:

- **Runs PowerShell on your PC, remotely.** Your Instinct sends `dopex_ctl.py run <pc> "<command>"`; Dopex executes it and sends the output back.
- **Pairs by QR, with approval on the PC.** Nothing is shared until someone at the PC checks the fingerprint and presses **Allow**.
- **Signs and encrypts everything end to end.** Every command is Ed25519-signed (timestamp window, one-time nonce, replay rejected) and encrypted to the PC key; results are encrypted back (X25519 + HKDF + AES-GCM). The relay only ever sees ciphertext, metadata and timestamps.
- **Opt-in capabilities, switchable only on the PC:** **Screen** (`@screen` screenshots), **Files** (`@files` / `@file` browse and preview) and **Tools** (named commands the PC owner registers). All off by default, and the controller cannot switch them on remotely.
- **A small Dopex character sits in the taskbar** (bottom left, next to your icons) and reacts to what your PC is doing. Click it to open Dopex. The tray icon stays, and its menu can hide the character. If the WebView2 runtime is missing, only the tray icon shows.
- **Full audit log.** Every command and every capability change is written to the log on the PC.
- **STOP.** One press on the PC kills running commands, unpairs and pauses Dopex.
- One small file (`dopex.exe`, Go, no Node, no Python on the PC). Closed source.

## Install (Windows)

1. Download `dopex.exe` from the [download page](https://dopex.lovable.app/download) or the Releases page.
2. Double click it. Pick **Standard** (recommended, no admin) or **Full control** (Windows service, asks for permission).
   ![Installer](docs/1-installer.png)
3. A window opens with a QR code.

## Price and activation

- **10 minutes free on every PC**, starting from the first launch.
- After the trial, Dopex asks for an activation code. One code unlocks one PC and stays valid: **200 EGP**, no renewal.
- Codes are sold on WhatsApp at [+201021714351](https://wa.me/201021714351). You pay there and the code comes back in the same chat.
- Paste the code into the code window inside Dopex and press **Activate**. You can check a code before you need it at [dopex.lovable.app/activate](https://dopex.lovable.app/activate).
- Moving to a new PC: message the same number and it is sorted out for you.

## Updates

Dopex checks for a new release about every 3 hours. When one is published it shows an **Update to X** button in its window. Nothing installs by itself: you press the button. Dopex downloads the new `dopex.exe`, checks its SHA-256 and an Ed25519 signature made with the maintainer's release key (the public key is built into the app), swaps the file, and restarts. Pairing and settings stay. If the new version does not start, the old one is put back. Older versions and unsigned files are refused. Details in SECURITY-DESIGN.md.

## Pair

1. Send a screenshot of the QR to your own assistant and say "pair my Dopex".
2. Your assistant runs `controller/dopex_ctl.py pair <link-or-code>` and tells you a fingerprint.
3. On the PC, check the fingerprint matches, then press **Allow**.

Then your assistant can run `dopex_ctl.py run <pc> "<powershell>"`. See [PAIRING.md](PAIRING.md). If the assistant's keys are ever lost, [AGENTS.md](AGENTS.md) has the recovery and heartbeat steps (`controller/dopex_keys.py`, `controller/dopex_ping.py`).

The `controller/` folder here is the current client, kept in step with the app; if an assistant already has an older copy, replace it with the one from this repository.

## Opt-in capabilities (Screen, Files, Tools)

Three stronger capabilities are built in but **off by default**. Only someone at the PC can turn one on, from the **Capabilities** panel in the Dopex window. Every change and every use is written to the on-PC log. The controller cannot switch them on remotely.

- **Screen:** `@screen` returns a screenshot (PNG). Also viewable from the Screen tab on the PC.
- **Files:** `@files <folder>` lists a folder, `@file <path>` previews a file. Also browsable from the Files tab on the PC.
- **Tools:** named commands the PC owner registers in `tools.json` in the Dopex data folder (`[{"id":"hello","name":"Hello","desc":"...","ask":"...","command":"echo hi"}]`). The Tools tab lists them; `@tool <id>` runs one.

Example: `dopex_ctl.py run my-laptop "@screen"` prints the screenshot as base64 once Screen is on.

## Security model

- **Default Standard mode** runs as you, no admin. Full mode is optional.
- **You approve pairing on the PC.** The Allow button is bound to the exact keys shown (the relay rejects a swap).
- **Signed commands:** Ed25519 signature, timestamp window, one-time nonce (replay is rejected), checked on the PC before running.
- **End to end encryption:** commands are encrypted to the PC key and results to your assistant key (X25519 + HKDF + AES-GCM). The relay owner and the relay database only see ciphertext, metadata and timestamps.
- **No account on the relay for the PC.** Each PC gets its own random token (stored hashed). The shared public key can only call the relay functions, which need those tokens. The relay's tables answer anonymous queries, but row-level security keeps them empty for anyone who is not that PC, and the command table refuses anonymous reads outright.
- **Log + STOP:** every command is logged on the PC. STOP kills running commands, unpairs and pauses Dopex.
- Your keys live in `~/.dopex/` (assistant side) and the Dopex data folder (PC side). Never share them.

What the relay operator can still see: that a PC exists, its chosen name, when it is online, command sizes and times. Not commands or output.

## Download and verify

Download `dopex.exe`, `dopex.exe.sha256` and `dopex.exe.sig` from the [Releases page](https://github.com/ybgh9hc8hm-source/dopex/releases/latest). Check the hash (`certutil -hashfile dopex.exe SHA256`) against the `.sha256` file. The `.sig` file is an Ed25519 signature that Dopex itself checks when it updates.

## Honest limits

This gives an assistant control of a PC. Only pair an assistant you trust. Standard mode can do anything your Windows user can do. Review the log. Report problems via GitHub issues on this repository.

## License and brand

Dopex is closed source: this repository holds the downloads (Releases), the docs and the pairing controller scripts. The app source is in a private repository. dopex.exe is licensed under the terms in LICENSE: a 10-minute trial on every PC, then a lifetime code per PC for 200 EGP. The controller scripts are MIT. The name Dopex and the DOPEX wordmark are brand assets, see NOTICE.md. Acceptable use: ACCEPTABLE-USE.md. Design and limits: SECURITY-DESIGN.md.
