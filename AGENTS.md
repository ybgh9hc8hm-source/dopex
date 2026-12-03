# AGENTS.md - for the assistant driving this PC

You reach someone's Windows PC with `controller/dopex_ctl.py`. It needs the
controller keys in `$DOPEX_HOME/pcs.json` (default `~/.dopex/pcs.json`), which
live **only on your side**: the PC keeps your public keys, never your private
ones. If your environment is wiped, the keys are gone unless you backed them up.

## Before you ask anyone to pair again

1. `python3 controller/dopex_keys.py status` - do you have keys, and for which PC?
2. Look in the user's vault for `Dopex controller keys - <pc name> (<machine id, first 8>)`.
   Copy it out and put it in place:
   ```bash
   tools vault write-file --key password --name "Dopex controller keys - <pc> (<id>)" \
     --return-channel <the channel you are talking to the user on>
   python3 controller/dopex_keys.py restore --from <the path it returned>
   python3 controller/dopex_ctl.py info <pc>
   ```
3. Only if there is no backup: ask the user to open Dopex on the PC and press
   **Reconnect**, then send you the code or the pairing link.
   ```bash
   python3 controller/dopex_ctl.py pair "<code or link>" --name <pc>
   ```
   Read them the fingerprint it prints; they check it on the PC and press
   **Allow**. Their current assistant keeps working until they press it, and a
   code nobody uses expires after 15 minutes.

## After any pairing

```bash
python3 controller/dopex_keys.py backup --out /tmp/pcs.json
```
Store that file in the user's vault as a login named
`Dopex controller keys - <pc name> (<machine id, first 8>)`, then delete the copy.
This is what makes step 3 unnecessary next time.

## While you work

The PC shows **Assistant connected** only if something reached it in the last two
minutes; otherwise it shows the age of the last contact and, after two minutes,
**Assistant not reachable**. Keep it honest with a heartbeat:

```bash
python3 controller/dopex_ping.py --pc <pc>        # every 45s until stopped
python3 controller/dopex_ping.py --pc <pc> --once # one beat
```

A ping refused with `denied` means the PC no longer accepts these keys: stop and
use the Reconnect steps above.

## Never

- Ask the user to unpair, or send `__UNPAIR__` or press STOP, to fix a key problem.
- Print, paste or commit the key file.
- Start a new pairing while a vault backup exists. Check first.
