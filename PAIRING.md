# Pairing and use

```
python3 controller/dopex_ctl.py pair "<link from QR>" --name my-laptop
# on the PC: confirm the fingerprint, press Allow
python3 controller/dopex_ctl.py info my-laptop
python3 controller/dopex_ctl.py run my-laptop "Get-ComputerInfo | Select CsName" --timeout 60
```

Codes are single use and expire in 15 minutes ("New code" on the PC screen). Controller keys are stored in `~/.dopex/` (mode 600).

Un-pair: press STOP or "Unpair" on the PC, or uninstall.

## Opt-in capabilities

Screen, Files and Tools start **off**. Someone at the PC turns one on in the
Capabilities panel of the Dopex window; the controller cannot. When on:

```
python3 controller/dopex_ctl.py run my-laptop "@screen"            # screenshot, base64 PNG
python3 controller/dopex_ctl.py run my-laptop "@files C:\Users\me" # folder listing (JSON)
python3 controller/dopex_ctl.py run my-laptop "@file C:\notes.txt" # text preview (JSON)
python3 controller/dopex_ctl.py run my-laptop "@tool hello"        # a tool from tools.json on the PC
```

Every change and every use is written to the on-PC log.
