#!/usr/bin/env python3
"""Heartbeat so the PC can tell the truth about whether an assistant is there.

The PC cannot see the assistant. While you are working with a PC it shows
"connected" only if something reached it in the last two minutes, so send a
ping every 45 seconds:

  python3 controller/dopex_ping.py --pc my-laptop          # until stopped
  python3 controller/dopex_ping.py --pc my-laptop --once   # one beat

Keys come from the same place as the controller ($DOPEX_HOME/pcs.json).
A failed ping means the PC no longer accepts these keys: stop and report it.
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request

RELAY = os.environ.get("DOPEX_RELAY", "https://axxgypynnnexhokvsuno.supabase.co")
ANON = os.environ.get("DOPEX_ANON", "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImF4eGd5cHlubm5leGhva3ZzdW5vIiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTQ4NzU0MDcsImV4cCI6MjExMDQ1MTQwN30.nZps_zN2ot4fCtxKJg-FX0DwCKGu-P_h_rRhIO1g0gE")
HOME = os.environ.get("DOPEX_HOME", os.path.expanduser("~/.dopex"))


def load(pc):
    path = os.path.join(HOME, "pcs.json")
    if not os.path.exists(path):
        sys.exit("no controller keys at %s - run controller/dopex_keys.py ensure" % path)
    d = json.load(open(path))
    if pc in d:
        return d[pc]
    for k, v in d.items():
        if v.get("machine_id", "").startswith(pc):
            return v
    sys.exit("unknown pc: " + pc)


def ping(v):
    body = json.dumps({"p_machine": v["machine_id"], "p_ctoken": v["ctoken"]}).encode()
    req = urllib.request.Request(RELAY + "/rest/v1/rpc/dx_ctrl_ping", body,
                                 {"apikey": ANON, "Authorization": "Bearer " + ANON, "Content-Type": "application/json"})
    try:
        return json.load(urllib.request.urlopen(req, timeout=15))
    except urllib.error.HTTPError as e:
        try:
            msg = json.load(e).get("message")
        except Exception:
            msg = str(e.code)
        raise SystemExit("ping refused: %s" % msg)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--pc", required=True)
    p.add_argument("--every", type=int, default=45)
    p.add_argument("--once", action="store_true")
    a = p.parse_args()
    v = load(a.pc)
    while True:
        r = ping(v)
        print("ping ok %s" % (r.get("state", "")))
        sys.stdout.flush()
        if a.once:
            return
        time.sleep(max(10, a.every))


if __name__ == "__main__":
    main()
