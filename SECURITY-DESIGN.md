# Anti-abuse design

Built in now:
- **Consent:** nothing runs until the person at the PC presses Allow, bound to the exact keys and fingerprint shown. There is no silent pairing.
- **Visible:** an on-screen status and a local activity log of every command. The log is kept only on the PC.
- **STOP:** one button kills running commands, unpairs and pauses the app. The relay then refuses the old controller.
- **Signed commands:** Ed25519 signature, timestamp window and one-time nonce, checked on the PC. End to end encryption of commands and results.
- **Revocation:** unpair from the PC at any time; stopped or unpaired PCs reject the old controller.
- **Single-use pairing code** that expires in 15 minutes.
- **No admin by default.** Full control is an optional, separate install that asks Windows.
- **Opt-in extras:** Screen, Files and Tools are off by default. Only someone at the PC can turn one on (Capabilities panel). The controller cannot enable them remotely, and every change and every use is logged.

## Updates

- **You press the button.** Dopex checks for a new release about every 3 hours and only shows "Update to X". It never installs silently.
- **The check does not depend on an API quota.** Every release carries a small `version.json`, read from the latest-release download path (a plain redirect with no quota). The GitHub API remains only as a fallback for releases that predate it, which is how an earlier version could show no update at all when the address had used up the API's 60 requests an hour.
- **Two checks before anything is swapped.** The release must have `dopex.exe`, `dopex.exe.sha256` and `dopex.exe.sig` (current releases also carry `version.json`). The SHA-256 must match, and the Ed25519 signature over `dopex-update-v1`, the tag and the hash must verify against the public key embedded in the running exe. The private release key is never on GitHub. Someone who gets write access to this page or the release page still cannot publish an update that Dopex accepts.
- **Downloads only** from `https://github.com/ybgh9hc8hm-source/dopex/releases/download/`.
- **No downgrades.** The new tag must be newer than the running version. The new exe must report that same version.
- **Safe swap.** A helper renames the running exe to `.old`, puts the new one in place, starts it, and needs it to answer health checks for a while. If it does not, the old exe is restored and started again. Result and log are written to the data folder (`update-result.json`, `update.log`).
- **Pairing and config are kept** (they live in the data folder, not in the exe).
- Not covered: if the release private key is stolen, an attacker could sign a bad update. Protect it. A new key means shipping a release signed with the old one that embeds the new public key.

Not done yet (honest list):
- Rate limiting of wrong pairing codes on the relay (the code is 40 bits and single use, but guesses are not yet throttled).
- Code signing of the exe (Windows SmartScreen will warn).
- Reproducible builds. Each release ships a SHA-256 and a signature, but the source is not public, so nobody else can rebuild it.

Limits: the app source is closed (it lives in a private repository). You can not audit it line by line, so trust rests on the design above, the signed releases and the on-PC log. A license, a trademark and a design that favors the PC owner reduce abuse, they do not prevent it.
