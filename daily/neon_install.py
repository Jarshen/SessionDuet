"""Install the SessionDuet component through the official per-user sidecar settings."""
import json
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

NAME = "ccbridge-neon"


def update(path, edit):
    path.parent.mkdir(exist_ok=True, parents=True)
    old = path.read_bytes() if path.is_file() else None
    data = json.loads(old.decode("utf-8-sig")) if old else {}
    before = json.dumps(data)
    edit(data)
    if json.dumps(data) == before:
        return
    with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write((json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    if (path.read_bytes() if path.is_file() else None) != old:
        raise RuntimeError("配置已变化，请刷新后再试")
    Path(tmp.name).replace(path)


def install(config, enable):
    entry = Path(__file__).resolve().with_name("neon_sidecar.py")

    def definition(data):
        if data and str(entry) not in data.get("args", []):
            raise ValueError("已有同名扩展，保留原配置")
        data.update(display_name="SessionDuet · Neon ↔ Astra",
                    description="仅投递已配对的本机消息，保留原生会话。",
                    command=sys.executable, args=["-B", "-X", "utf8", str(entry)],
                    restart_policy="on-failure")

    def switch(data):
        data.setdefault("sidecars", {}).setdefault(NAME, {})["enabled"] = enable

    update(config / "sidecars" / NAME / "sidecar.json", definition)
    update(config / "config.json", switch)


if __name__ == "__main__":
    if sys.argv[1:] not in (["enable"], ["disable"]):
        raise SystemExit("neon_install.py enable|disable")
    install(Path.home() / ".gemini" / "config", sys.argv[1] == "enable")
