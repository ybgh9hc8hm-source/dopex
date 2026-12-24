#!/usr/bin/env python3
"""Dopex controller. Runs on YOUR side (your agent or your own computer), never on the PC being controlled.
Needs: pip install cryptography
Keys live in ~/.dopex/ (mode 600). Never share that folder.

  dopex_ctl.py pair  <CODE> [--name pcname]   pair with the code from the PC screen
  dopex_ctl.py list                           paired PCs
  dopex_ctl.py info  <pc>                     state / online
  dopex_ctl.py run   <pc> "<powershell>" [--timeout 60] [--file script.ps1] [--stats]
  dopex_ctl.py serve [--idle 1800]            keep a warm daemon (run starts one by itself)
  dopex_ctl.py ping  <pc>                     one heartbeat: refresh the PC's "assistant connected"
  dopex_ctl.py watch <pc> [--every 45]        keep pinging; the PC goes "not reachable" after 2 min
                                              of silence, so ping while an assistant is working

Speed notes: one TLS connection is reused for every call, the submit goes out at
once, and the wait for the result is a single long poll that the relay answers the
instant the PC reports back (older relays that do not long poll fall back to a
tight 60 ms poll). One call can carry a whole script, so a task that needs several
steps should be sent as one script rather than one call per step.
"""
import sys, os, json, time, base64, hashlib, secrets, urllib.request, urllib.error, datetime, argparse, http.client
from cryptography.hazmat.primitives.asymmetric import ed25519, x25519
from cryptography.hazmat.primitives import serialization, hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

RELAY = os.environ.get("DOPEX_RELAY", "https://axxgypynnnexhokvsuno.supabase.co")
ANON = os.environ.get("DOPEX_ANON", "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImF4eGd5cHlubm5leGhva3ZzdW5vIiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTQ4NzU0MDcsImV4cCI6MjExMDQ1MTQwN30.nZps_zN2ot4fCtxKJg-FX0DwCKGu-P_h_rRhIO1g0gE")
HOME = os.environ.get("DOPEX_HOME", os.path.expanduser("~/.dopex"))
# How long each result call waits before returning "still running". 20 is right once
# relay patch 7 is applied (presence update moved after the wait, so a long wait holds
# no lock). Until then a long wait holds a row lock that can stop the PC from polling,
# so keep it short: the wait costs an extra call only when a command is genuinely slow.
WAIT = int(os.environ.get("DOPEX_WAIT", "20"))
RAW = serialization.Encoding.Raw, serialization.PublicFormat.Raw
RAWPRIV = serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption()

def b64(b): return base64.b64encode(b).decode()

_host = RELAY.split("://", 1)[-1].split("/")[0]
_DBG = os.environ.get("DOPEX_DEBUG")

def _dbg(msg):
    if not _DBG:
        return
    try:
        with open(_DBG, "a") as f:
            f.write("%.3f %d %s\n" % (time.time(), os.getpid(), msg))
    except Exception:
        pass
_conn = None
LONG_POLL = True   # set to False if the relay has no p_wait on dx_ctrl_get
# dx_ctrl_call (one relay trip for submit + wait) was tried and withdrawn: the INSERT
# is invisible to the PC's poll until the call commits, so the PC could never see the
# command while the call waited. A command stays two trips.

def _newconn():
    global _conn
    _conn = http.client.HTTPSConnection(_host, timeout=70)

def rpc(fn, args):
    """One PostgREST call on a kept-alive connection. A dead connection is retried once."""
    global _conn
    body = json.dumps(args).encode()
    hdr = {"apikey": ANON, "Authorization": "Bearer " + ANON, "Content-Type": "application/json"}
    for attempt in (1, 2):
        if _conn is None:
            _newconn()
            _dbg("conn-open")
        else:
            _dbg("conn-reuse")
        t_rpc = time.time()
        try:
            _conn.request("POST", "/rest/v1/rpc/" + fn, body, hdr)
            resp = _conn.getresponse()
            data = resp.read()
            _dbg("rpc %s %.0fms status=%d" % (fn, (time.time() - t_rpc) * 1000, resp.status))
            break
        except (http.client.HTTPException, OSError) as e:
            _dbg("rpc %s FAILED after %.0fms: %r (attempt %d)" % (fn, (time.time() - t_rpc) * 1000, e, attempt))
            try: _conn.close()
            except Exception: pass
            _conn = None
            if attempt == 2:
                raise
    if resp.status >= 300:
        try: m = json.loads(data).get("message")
        except Exception: m = None
        if not m:
            m = "http %d %s" % (resp.status, data[:200].decode("utf-8", "replace"))
        if "p_wait" in m or "Could not find the function" in m:
            raise MissingLongPoll(m)
        sys.exit("relay error: " + str(m))
    return json.loads(data) if data else None

class MissingLongPoll(Exception): pass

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

def _run_once(pc, command, timeout, stats=False):
    """One command, end to end. Returns a dict; never raises for a normal failure."""
    global LONG_POLL
    t_start = time.time()
    v = find(load(), pc); mid = v["machine_id"]
    sk = ed25519.Ed25519PrivateKey.from_private_bytes(base64.b64decode(v["sign_priv"]))
    ek = x25519.X25519PrivateKey.from_private_bytes(base64.b64decode(v["enc_priv"]))
    ts = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    nonce = secrets.token_hex(16); tms = timeout * 1000
    data = f"DX1\n{mid}\n{ts}\n{nonce}\n{tms}\n{hashlib.sha256(command.encode()).hexdigest()}".encode()
    sig = b64(sk.sign(data))
    enc = seal(v["dev_enc_pub"], "cmd", json.dumps({"command": command}).encode())
    global COMBINED
    envelope = {"p_machine": mid, "p_ctoken": v["ctoken"], "p_ts": ts, "p_nonce": nonce,
                "p_timeout": tms, "p_sig": sig, "p_cmd_enc": enc}
    t0 = time.time()
    cid = rpc("dx_ctrl_submit", envelope)["id"]
    t_submit = time.time() - t0
    end = time.time() + timeout + 60
    polls = 0; t_result = None; g = None
    while time.time() < end:
        polls += 1
        if LONG_POLL:
            try:
                g = rpc("dx_ctrl_get", {"p_machine": mid, "p_ctoken": v["ctoken"], "p_cmd": cid, "p_wait": WAIT})
            except MissingLongPoll:
                LONG_POLL = False
                continue
        else:
            g = rpc("dx_ctrl_get", {"p_machine": mid, "p_ctoken": v["ctoken"], "p_cmd": cid})
        if g.get("result_enc") or g["status"] in ("done", "failed", "timeout", "killed"):
            t_result = time.time(); break
        if not LONG_POLL:
            time.sleep(0.06)
    out = {"stdout": "", "stderr": "", "code": None, "outcome": None, "status": None, "polls": polls,
           "long_poll": LONG_POLL, "submit_ms": round(t_submit * 1000),
           "wait_ms": round(((t_result or time.time()) - t0 - t_submit) * 1000),
           "total_ms": round((time.time() - t_start) * 1000)}
    if g is None or t_result is None:
        out["status"] = "timed out waiting"
        return out
    if g.get("result_enc"):
        r = json.loads(opn(ek, "res", g["result_enc"]))
        out.update(stdout=r.get("stdout", ""), stderr=r.get("stderr", ""), code=r.get("code"), outcome=r.get("outcome"))
    else:
        out["status"] = g["status"]
    return out


def _print_result(res):
    if res.get("stdout"):
        sys.stdout.write(res["stdout"])
    if res.get("stderr"):
        sys.stderr.write(res["stderr"])
    if res.get("code") is not None:
        print(f"\n[exit {res.get('code')} {res.get('outcome')}]")
    elif res.get("status"):
        print("status", res["status"])


def cmd_run(a):
    command = a.command
    if a.file:
        command = open(a.file, "r", encoding="utf-8-sig").read()
    res = _client_run(a.pc, command, a.timeout)
    _print_result(res)
    if a.stats:
        print("[stats] submit=%sms wait=%sms total=%sms polls=%s long_poll=%s via=%s combined=%s" % (
            res.get("submit_ms"), res.get("wait_ms"), res.get("total_ms"),
            res.get("polls"), res.get("long_poll"), res.get("via", "direct"), res.get("combined")), file=sys.stderr)


# --- warm daemon -----------------------------------------------------------
# Starting Python and a fresh TLS connection for every command cost about half a
# second per command, more than everything the PC does. The daemon keeps both
# alive and answers over a unix socket in a millisecond or two. It is optional:
# if it is not running (or dies) run falls back to doing the work itself.

SOCK = os.environ.get("DOPEX_SOCK", os.path.join(HOME, "ctl.sock"))

def _client_run(pc, command, timeout):
    import socket as sk
    for attempt in (1, 2):
        if not os.path.exists(SOCK):
            _spawn_daemon()
        try:
            s = sk.socket(sk.AF_UNIX, sk.SOCK_STREAM); s.settimeout(timeout + 90)
            s.connect(SOCK)
            s.sendall(json.dumps({"op": "run", "pc": pc, "command": command, "timeout": timeout}).encode() + b"\n")
            buf = b""
            while not buf.endswith(b"\n"):
                chunk = s.recv(1 << 20)
                if not chunk: break
                buf += chunk
            s.close()
            if not buf:
                raise OSError("daemon closed")
            res = json.loads(buf)
            if res.get("error"):
                # The daemon answered, so it is alive; the command may already have
                # run. Never send it again: report the failure.
                return {"stdout": "", "stderr": "controller error: " + str(res["error"]), "code": 1,
                        "outcome": "failed", "via": "daemon", "submit_ms": None, "wait_ms": None,
                        "total_ms": None, "polls": None, "long_poll": None}
            res["via"] = "daemon"
            return res
        except (OSError, ValueError):
            try: os.unlink(SOCK)
            except OSError: pass
            if attempt == 2:
                res = _run_once(pc, command, timeout)
                res["via"] = "direct"
                return res
    res = _run_once(pc, command, timeout); res["via"] = "direct"; return res

def _spawn_daemon():
    import subprocess
    try:
        subprocess.Popen([sys.executable, os.path.abspath(__file__), "serve"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         stdin=subprocess.DEVNULL, start_new_session=True, close_fds=True)
    except Exception:
        return
    for _ in range(60):
        if os.path.exists(SOCK):
            return
        time.sleep(0.02)

def cmd_serve(a):
    import socket as sk, threading
    idle = max(60, a.idle)
    try: os.unlink(SOCK)
    except OSError: pass
    os.makedirs(HOME, mode=0o700, exist_ok=True)
    srv = sk.socket(sk.AF_UNIX, sk.SOCK_STREAM)
    srv.bind(SOCK); os.chmod(SOCK, 0o600); srv.listen(16)
    srv.settimeout(idle)
    lock = threading.Lock()
    last = time.time()
    while time.time() - last < idle:
        try:
            conn, _ = srv.accept()
        except sk.timeout:
            break
        except OSError:
            break
        last = time.time()
        try:
            conn.settimeout(900)
            buf = b""
            while not buf.endswith(b"\n"):
                chunk = conn.recv(1 << 20)
                if not chunk: break
                buf += chunk
            req = json.loads(buf or b"{}")
            with lock:
                if req.get("op") == "run":
                    res = _run_once(req.get("pc", ""), req.get("command", ""), int(req.get("timeout", 60)))
                elif req.get("op") == "ping":
                    res = {"ok": True}
                else:
                    res = {"error": "unknown op"}
            conn.sendall(json.dumps(res).encode() + b"\n")
        except Exception as e:
            try: conn.sendall(json.dumps({"error": str(e)}).encode() + b"\n")
            except Exception: pass
        finally:
            try: conn.close()
            except Exception: pass
    try: os.unlink(SOCK)
    except OSError: pass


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
x = s.add_parser("run"); x.add_argument("pc"); x.add_argument("command", nargs="?", default=""); x.add_argument("--file")
x.add_argument("--timeout", type=int, default=60); x.add_argument("--stats", action="store_true"); x.set_defaults(f=cmd_run)
x = s.add_parser("serve"); x.add_argument("--idle", type=int, default=1800); x.set_defaults(f=cmd_serve)
x = s.add_parser("ping"); x.add_argument("pc"); x.set_defaults(f=cmd_ping)
x = s.add_parser("watch"); x.add_argument("pc"); x.add_argument("--every", type=int, default=45); x.add_argument("--seconds", type=int, default=0); x.set_defaults(f=cmd_watch)
a = p.parse_args(); a.f(a)
