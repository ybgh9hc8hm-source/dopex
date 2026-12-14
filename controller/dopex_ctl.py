#!/usr/bin/env python3
"""Dopex controller. Runs on YOUR side (your agent or your own computer), never on the PC being controlled.
Needs: pip install cryptography
Keys live in ~/.dopex/ (mode 600). Never share that folder.

  dopex_ctl.py pair  <CODE> [--name pcname]   pair with the code from the PC screen
  dopex_ctl.py list                           paired PCs
  dopex_ctl.py info  <pc>                     state / online
  dopex_ctl.py run   <pc> "<powershell>" [--timeout 60]
  dopex_ctl.py ping  <pc>                     one heartbeat: refresh the PC's "assistant connected"
  dopex_ctl.py watch <pc> [--every 45]        keep pinging; the PC goes "not reachable" after 2 min
                                              of silence, so ping while an assistant is working
"""
import sys, os, json, time, base64, hashlib, secrets, urllib.request, urllib.error, datetime, argparse
from cryptography.hazmat.primitives.asymmetric import ed25519, x25519
from cryptography.hazmat.primitives import serialization, hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

RELAY = os.environ.get("DOPEX_RELAY", "https://axxgypynnnexhokvsuno.supabase.co")
ANON = os.environ.get("DOPEX_ANON", "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImF4eGd5cHlubm5leGhva3ZzdW5vIiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTQ4NzU0MDcsImV4cCI6MjExMDQ1MTQwN30.nZps_zN2ot4fCtxKJg-FX0DwCKGu-P_h_rRhIO1g0gE")
HOME = os.environ.get("DOPEX_HOME", os.path.expanduser("~/.dopex"))
RAW = serialization.Encoding.Raw, serialization.PublicFormat.Raw
RAWPRIV = serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption()

def b64(b): return base64.b64encode(b).decode()
def rpc(fn, args):
    req = urllib.request.Request(f"{RELAY}/rest/v1/rpc/{fn}", json.dumps(args).encode(),
        {"apikey": ANON, "Authorization": "Bearer " + ANON, "Content-Type": "application/json"})
    try:
        return json.load(urllib.request.urlopen(req, timeout=30))
    except urllib.error.HTTPError as e:
        try: m = json.load(e).get("message")
        except Exception: m = str(e.code)
        sys.exit("relay error: " + str(m))

def hk(shared, info): return HKDF(hashes.SHA256(), 32, None, b"dopex-v1|" + info.encode()).derive(shared)
def seal(pub_b64, info, plain):
    eph = x25519.X25519PrivateKey.generate()
    key = hk(eph.exchange(x25519.X25519PublicKey.from_public_bytes(base64.b64decode(pub_b64))), info)
    n = os.urandom(12)
    return b64(eph.public_key().public_bytes(*RAW) + n + AESGCM(key).encrypt(n, plain, None))
def opn(priv, info, env_b64):
    env = base64.b64decode(env_b64)
    key = hk(priv.exchange(x25519.X25519PublicKey.from_public_bytes(env[:32])), info)
    return AESGCM(key).decrypt(env[32:44], env[44:], None)

def load():
    p = os.path.join(HOME, "pcs.json")
    return json.load(open(p)) if os.path.exists(p) else {}
def save(d):
    os.makedirs(HOME, mode=0o700, exist_ok=True)
    p = os.path.join(HOME, "pcs.json")
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f: json.dump(d, f, indent=1)
def find(d, n):
    if n in d: return d[n]
    for k, v in d.items():
        if v["machine_id"].startswith(n): return v
    sys.exit("unknown pc: " + n)

def cmd_pair(a):
    code = a.code.strip()
    if "#dopex1." in code:  # the whole link from the QR works too
        pl = code.split("#dopex1.")[1].strip(); pl += "=" * (-len(pl) % 4)
        code = json.loads(base64.urlsafe_b64decode(pl))["c"]
    a.code = code
    sk = ed25519.Ed25519PrivateKey.generate(); ek = x25519.X25519PrivateKey.generate()
    sp = b64(sk.public_key().public_bytes(*RAW)); ep = b64(ek.public_key().public_bytes(*RAW))
    r = rpc("dx_claim", {"p_code": a.code, "p_sign_pub": sp, "p_enc_pub": ep})
    d = load(); name = a.name or r["name"]
    d[name] = {"machine_id": r["machine_id"], "ctoken": r["controller_token"], "dev_enc_pub": r["dev_enc_pub"],
               "sign_priv": b64(sk.private_bytes(*RAWPRIV)), "enc_priv": b64(ek.private_bytes(*RAWPRIV))}
    save(d)
    fp = hashlib.sha256(base64.b64decode(sp)).hexdigest()[:16].upper()
    print(f"claimed '{name}'. Waiting for the person at the PC to press Allow.")
    print("fingerprint shown on the PC must be: " + " ".join(fp[i:i+4] for i in range(0, 16, 4)))

def cmd_info(a):
    v = find(load(), a.pc)
    print(json.dumps(rpc("dx_ctrl_info", {"p_machine": v["machine_id"], "p_ctoken": v["ctoken"]})))

def cmd_list(a):
    for k, v in load().items(): print(k, v["machine_id"])

def cmd_run(a):
    v = find(load(), a.pc); mid = v["machine_id"]
    sk = ed25519.Ed25519PrivateKey.from_private_bytes(base64.b64decode(v["sign_priv"]))
    ek = x25519.X25519PrivateKey.from_private_bytes(base64.b64decode(v["enc_priv"]))
    ts = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    nonce = secrets.token_hex(16); tms = a.timeout * 1000
    data = f"DX1\n{mid}\n{ts}\n{nonce}\n{tms}\n{hashlib.sha256(a.command.encode()).hexdigest()}".encode()
    sig = b64(sk.sign(data))
    enc = seal(v["dev_enc_pub"], "cmd", json.dumps({"command": a.command}).encode())
    cid = rpc("dx_ctrl_submit", {"p_machine": mid, "p_ctoken": v["ctoken"], "p_ts": ts, "p_nonce": nonce,
                                  "p_timeout": tms, "p_sig": sig, "p_cmd_enc": enc})["id"]
    end = time.time() + a.timeout + 60
    waits = (0.1, 0.2, 0.35, 0.6, 0.9)  # escalating backoff: catch a fast result in ~0.1s, then settle
    polls = 0
    while time.time() < end:
        g = rpc("dx_ctrl_get", {"p_machine": mid, "p_ctoken": v["ctoken"], "p_cmd": cid})
        polls += 1
        if g["status"] in ("done", "failed", "timeout", "killed") or (g.get("result_enc")):
            if g.get("result_enc"):
                r = json.loads(opn(ek, "res", g["result_enc"]))
                sys.stdout.write(r.get("stdout", "")); sys.stderr.write(r.get("stderr", ""))
                print(f"\n[exit {r.get('code')} {r.get('outcome')}]"); return
            print("status", g["status"]); return
        time.sleep(waits[polls - 1] if polls <= len(waits) else 1.5)
    print("timed out waiting")

def cmd_ping(a):
    v = find(load(), a.pc)
    print(json.dumps(rpc("dx_ctrl_ping", {"p_machine": v["machine_id"], "p_ctoken": v["ctoken"]})))

def cmd_watch(a):
    # The PC calls the assistant unreachable after 2 minutes of silence
    # (assistantStaleAfter). Nothing is broken when it says that, but it looks
    # broken, so an assistant that is sitting there should keep the beat.
    v = find(load(), a.pc); mid, tok = v["machine_id"], v["ctoken"]
    every = max(10, a.every)
    end = time.time() + a.seconds if a.seconds else None
    print(f"pinging {a.pc} every {every}s" + (f" for {a.seconds}s" if a.seconds else "") + " (Ctrl-C to stop)", flush=True)
    while True:
        stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%H:%M:%SZ")
        try:
            print(stamp, rpc("dx_ctrl_ping", {"p_machine": mid, "p_ctoken": tok}).get("state"), flush=True)
        except SystemExit as e:
            print(stamp, "error:", e, flush=True)
        if end and time.time() >= end:
            return
        time.sleep(every)

p = argparse.ArgumentParser(); s = p.add_subparsers(dest="c", required=True)
x = s.add_parser("pair"); x.add_argument("code"); x.add_argument("--name"); x.set_defaults(f=cmd_pair)
x = s.add_parser("list"); x.set_defaults(f=cmd_list)
x = s.add_parser("info"); x.add_argument("pc"); x.set_defaults(f=cmd_info)
x = s.add_parser("run"); x.add_argument("pc"); x.add_argument("command"); x.add_argument("--timeout", type=int, default=60); x.set_defaults(f=cmd_run)
x = s.add_parser("ping"); x.add_argument("pc"); x.set_defaults(f=cmd_ping)
x = s.add_parser("watch"); x.add_argument("pc"); x.add_argument("--every", type=int, default=45); x.add_argument("--seconds", type=int, default=0); x.set_defaults(f=cmd_watch)
a = p.parse_args(); a.f(a)
