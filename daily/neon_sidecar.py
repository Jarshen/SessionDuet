"""Antigravity App entry point. Use only the agentapi supplied by the App."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import time

HERE = Path(__file__).resolve().parent
STATE = HERE / "data" / "neon"


def report(**details):
    STATE.mkdir(parents=True, exist_ok=True)
    tmp = STATE / f"{os.getpid()}.tmp"
    tmp.write_text(json.dumps(dict(details, pid=os.getpid(), time=time.time())), encoding="utf-8")
    # Windows may temporarily lock the target while the desktop panel reads it.
    for delay in (0.03, 0.08, 0.2):
        try:
            tmp.replace(STATE / "status.json")
            return
        except PermissionError:
            time.sleep(delay)


def main():
    # Never export the sidecar's environment to helpers or to the registry.
    exe = shutil.which("agentapi")
    info = {"agentapi": exe, "central_roles": True}
    if exe:
        try:
            result = subprocess.run([exe, "--help"], capture_output=True, timeout=8,
                                    creationflags=subprocess.CREATE_NO_WINDOW)
            info["help"] = (result.stdout + result.stderr).decode("utf-8", "replace")[:1800]
        except (OSError, subprocess.TimeoutExpired) as exc:
            info["error"] = type(exc).__name__
    report(**info)
    last_report = time.monotonic()
    last_check = 0
    while True:
        try:
            if exe and (STATE / "routes.json").is_file():
                from neon import HOOK_WAIT_SECONDS, TAKE_SECONDS, astra_inbox, deliver
                info["astra_inbox"] = callable(astra_inbox)
                info["hook_wait_seconds"] = HOOK_WAIT_SECONDS
                info["take_seconds"] = TAKE_SECONDS
                deliver(exe)
            info.pop("failure", None)
        except Exception as exc:
            info["failure"] = type(exc).__name__
        if exe and time.monotonic()-last_check>=5:
            last_check=time.monotonic()
            try:
                import neon_receipts
                info["wake_errors"] = neon_receipts.poll()
                info["wake_after_seconds"] = neon_receipts.WAIT
            except Exception as exc:
                # Receipt projection must never stop or retry delivery.
                info["wake_errors"] = [type(exc).__name__]
        time.sleep(2)
        if time.monotonic() - last_report >= 15:
            report(**info)
            last_report = time.monotonic()


if __name__ == "__main__":
    main()
