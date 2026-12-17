"""SessionDuet Neon preset. One isolated spool per project, no Claude DB writes."""
import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time
from uuid import UUID, uuid4

import pair_context
from neon_install import update
from zeroqueue import active as turn_active

HERE = Path(__file__).resolve().parent
RULES = HERE / "协作规则.md"
ROLES = HERE / "neon-preset"
STATE = HERE / "data" / "neon"
REGISTRY = STATE / "routes.json"
OPUS = HERE / "data" / "bridge.sqlite3"
DESKTOP = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
HOOK_WAIT_SECONDS = 300
TAKE_SECONDS = 45
APP = Path.home() / ".gemini" / "antigravity"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def uid(value):
    return str(UUID(str(value)))


def routes():
    return json.loads(REGISTRY.read_text("utf-8")) if REGISTRY.exists() else {}


def opus_bound(astra):
    if not OPUS.is_file():
        return False
    with closing(sqlite3.connect(OPUS.as_uri() + "?mode=ro", uri=True)) as conn:
        return bool(conn.execute("SELECT 1 FROM bindings WHERE active=1 AND desktop=?", (astra,)).fetchone())


def spool(folder, create=False, *, timeout=4):
    file = Path(folder) / ".ccbridge" / "mail.sqlite3"
    if file.resolve() != file:
        raise ValueError("消息库指向工作区外部")
    if create:
        file.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(file.as_uri() + ("?mode=rwc" if create else "?mode=rw"), uri=True, timeout=timeout)
    db.row_factory = sqlite3.Row
    if create:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS mail(
          seq INTEGER PRIMARY KEY, id TEXT UNIQUE NOT NULL, neon TEXT NOT NULL, astra TEXT NOT NULL,
          sender TEXT NOT NULL, body TEXT NOT NULL, state TEXT NOT NULL, created INTEGER NOT NULL,
          note TEXT NOT NULL DEFAULT '');
        CREATE TABLE IF NOT EXISTS seen(neon TEXT PRIMARY KEY, model TEXT, stamp INTEGER);
        """)
    return db


def role_text(folder, name, context=""):
    role = (ROLES / name).read_text("utf-8-sig").strip()
    shared = RULES.read_text("utf-8-sig").strip()
    if not role or not shared:
        raise ValueError("工作台分工文件为空")
    extra = folder / name
    if extra.is_file() and extra.resolve() == extra:
        local = hashlib.sha256(extra.read_bytes()).hexdigest()
        hint = f"请在本机阅读项目补充要求 {extra}，不需要转发文件。"
    else:
        local = hint = ""
    contact = ""
    if name == "Astra.md":
        contact = (f'用当前已配对线程发信，跨目录保留 --folder。\n'
                   f'python -B -X utf8 "{HERE / "neon.py"}" --folder "{folder}" send --text "正文"')
    text = "\n\n".join(filter(None, (role, shared, context, hint, contact)))
    return text, hashlib.sha256((text + local).encode()).hexdigest()


def role_update(db, folder, name, session, partner):
    db.execute("""CREATE TABLE IF NOT EXISTS role_versions(
        role TEXT, session TEXT, partner TEXT, digest TEXT NOT NULL,
        PRIMARY KEY(role,session))""")
    context = ""
    if partner:
        left, right = (session, partner) if name == "GEMINI.md" else (partner, session)
        context = pair_context.describe(pair_context.read(OPUS, f"neon:{left}:{right}"))
    text, digest = role_text(folder, name, context)
    row = db.execute("SELECT partner,digest FROM role_versions WHERE role=? AND session=?",
                     (name, session)).fetchone()
    if row and tuple(row) == (partner, digest):
        return "", None
    return text, (name, session, partner, digest)


def remember_role(db, version):
    if version:
        db.execute("INSERT OR REPLACE INTO role_versions VALUES(?,?,?,?)", version)


def register(folder, event):
    """Report only the App main session ID and model. Never log prompt or transcript."""
    cid = uid(event["conversationId"])
    if event.get("rootConversationId") and uid(event["rootConversationId"]) != cid:
        return {}
    base = APP / "brain" / cid
    if Path(event.get("transcriptPath", "")).expanduser().resolve().parent.parent != base / ".system_generated":
        return {}
    if folder not in [Path(p).resolve() for p in event.get("workspacePaths", [])]:
        return {}
    model = str(event.get("modelName", ""))[:100]
    with closing(spool(folder)) as db, db:
        db.execute("INSERT OR REPLACE INTO seen VALUES(?,?,?)", (cid, model, int(time.time())))
    if event.get("hookEventName") == "PreInvocation" and (event.get("invocationNum") or 0) <= 1:
        pair = routes().get(cid)
        active = pair and pair["active"] and Path(pair["folder"]) == folder
        if active:
            note = (f"SessionDuet 已配对。用 send_to_astra，conversation_id={cid}。"
                    "工具不可用时在项目根运行 "
                    f'python -B -X utf8 "{HERE / "neon.py"}" send --neon {cid} --text "正文"。')
        else:
            note = f"SessionDuet 本端 {cid} 尚未启用配对，暂不发信。仅在本项目内写入，环境变更与集成需另行确认。"
        if active and "neon" in model.lower():
            with closing(spool(folder)) as db, db:
                db.execute("BEGIN IMMEDIATE")
                rules, version = role_update(db, folder, "GEMINI.md", cid, pair["astra"])
                if rules:
                    note += "\n\n" + rules
                    remember_role(db, version)
        return {"injectSteps": [{"systemMessage": {"systemMessage": note}}]}
    return {}


def configure(folder):
    folder = folder.resolve()
    folder.mkdir(parents=True, exist_ok=True)
    with closing(spool(folder, True)):
        pass
    python = Path(sys.executable)
    if python.name.lower() == 'pythonw.exe':
        python = python.with_name('python.exe').resolve(strict=True)
    def hooks(data):
        command = subprocess.list2cmdline([str(python), "-B", "-X", "utf8",
                                           str(HERE / "neon.py"), "--folder", str(folder), "hook"])
        if any(c in command for c in "&|;<>^%`$()!\r\n'"):
            raise ValueError("项目路径含有不支持的命令字符")
        hook = {"type": "command", "command": command, "timeout": 6}
        entry = {"PreInvocation": [hook]}
        if data.setdefault("ccbridge-neon", entry) != entry:
            raise ValueError("已有不同的 ccbridge-neon hook")
    update(folder / ".agents" / "hooks.json", hooks)
    def mcp(data):
        entry = {"command": str(python),
                 "args": ["-B", "-X", "utf8", str(HERE / "neon_mcp.py"), str(folder)]}
        servers = data.setdefault("mcpServers", {})
        if servers.setdefault("ccbridge", entry) != entry:
            raise ValueError("已有不同的 ccbridge MCP 配置")
    update(folder / ".agents" / "mcp_config.json", mcp)
    return folder


def desktop_sessions(folder):
    import catalog
    index = catalog.default_paths()["desktop"]
    rows = catalog.list_sessions("desktop", index)
    # Codex tags dedicated, user-requested chats made by the Desktop app tool separately.
    # Keep the original Opus catalog unchanged.
    with closing(sqlite3.connect(index.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        columns = {r[1] for r in db.execute("PRAGMA table_info(threads)")}
        if {"thread_source", "originator", "agent_role", "agent_path", "agent_nickname"} <= columns:
            title = "coalesce(nullif(trim(name),''),title)" if "name" in columns else "title"
            for sid, label, cwd in db.execute(f"""SELECT id,{title},cwd FROM threads
                    WHERE thread_source='agent_created_thread' AND archived=0
                    AND source IN ('desktop','vscode')
                    AND lower(originator) IN ('codex desktop','codex_work_desktop')
                    AND coalesce(agent_role,'')='' AND coalesce(agent_path,'')=''
                    AND coalesce(agent_nickname,'')=''"""):
                project = catalog._windows_cwd(cwd)
                if project:
                    rows.append(dict(id=sid, cwd=project, title=label or sid))
    def proximity(row):
        cwd = Path(row["cwd"])
        return 0 if cwd == folder else 1 if cwd in folder.parents else 2
    return sorted(rows, key=proximity)


def bind(folder, neon, astra, *, replace=None, astra_cwd=None, slot=None):
    folder = folder.resolve(strict=True)
    neon, astra = uid(neon), uid(astra)
    selected = next((s for s in desktop_sessions(folder) if s["id"] == astra), None)
    if not selected or opus_bound(astra):
        raise ValueError("Astra 会话不可用或已配对 Opus，请刷新后重新选择")
    cwd = Path(selected["cwd"])
    if cwd != Path(astra_cwd or folder):
        raise ValueError("Astra 工作目录与确认信息不符，请刷新后重新选择")
    pair = dict(folder=str(folder), astra=astra, neon=neon,
                active=replace["active"] if replace is not None else True)
    if cwd != folder:
        pair["astra_cwd"] = str(cwd)

    def merge(data):
        if replace is not None:
            if Path(replace["folder"]) != folder or data.get(replace["neon"]) != replace:
                raise ValueError("配对已变化，请重新核对")
            del data[replace["neon"]]
        # The original pair keeps its folder key. Additional sidebar entries keep
        # a stable ID across endpoint changes. Delivery always uses both endpoints.
        occupied = {p.get("slot", "") for p in data.values() if Path(p["folder"]) == folder}
        chosen = replace.get("slot", "") if replace else slot
        if chosen is None:
            chosen = str(uuid4()) if "" in occupied else ""
        if chosen in occupied:
            raise ValueError("配对已变化，请刷新后重新核对")
        if chosen:
            pair["slot"] = uid(chosen)
        for old in data.values():
            if old["neon"] == neon or old["astra"] == astra:
                raise ValueError("所选会话已有配对，请选择其他会话")
        data[neon] = pair
        # A pre-upgrade database only has history for the original entry.
        if chosen or has_slots(db):
            db.execute("""CREATE TABLE IF NOT EXISTS pair_slots(
                neon TEXT, astra TEXT, slot TEXT NOT NULL, PRIMARY KEY(neon,astra))""")
            db.execute("INSERT OR REPLACE INTO pair_slots VALUES(?,?,?)", (neon,astra,chosen))

    with closing(spool(folder)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT model FROM seen WHERE neon=?", (neon,)).fetchone()
        if row is None:
            raise ValueError("未在项目 hook 见过此 App 会话")
        if "neon" not in row[0].lower():
            raise ValueError("请在图形会话选择 Neon 后再配对，当前为 " + row[0])
        if replace and head(db, replace):
            raise ValueError("请先处理未决消息，再更换会话。原配对已保留。")
        update(REGISTRY, merge)
    return pair


def has_slots(db):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='pair_slots'").fetchone()


def slot_mail(db, slot, mid=None):
    """Only messages belonging to this sidebar entry, including its previous endpoints."""
    if has_slots(db):
        sql = """SELECT m.* FROM mail m LEFT JOIN pair_slots s USING(neon,astra)
                 WHERE coalesce(s.slot,'')=?"""
        args = [slot]
    else:
        sql = "SELECT m.* FROM mail m WHERE ?=''"
        args = [slot]
    if mid is not None:
        sql += " AND m.id=?"
        args.append(mid)
    return db.execute(sql + " ORDER BY m.seq DESC", args)


def disconnect(folder, expected):
    with closing(spool(folder)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if head(db, expected):
            raise ValueError("请先核对未决消息或恢复原配对完成投递")
        def remove(data):
            if data.get(expected["neon"]) != expected or Path(expected["folder"]) != folder:
                raise ValueError("配对已经变化，请刷新核对")
            del data[expected["neon"]]
        update(REGISTRY, remove)


def enqueue(folder, sender, source, mid, body):
    mid, source = uid(mid), uid(source)
    if sender not in ("neon", "astra") or not body.strip() or len(body) > 2500 or "\0" in body:
        raise ValueError("信件应有 1–2500 个字符，长材料留在项目目录")
    pair = next((p for p in routes().values() if Path(p["folder"]) == folder and
                 p["active"] and p[sender] == source), None)
    if not pair:
        raise ValueError("发送会话与项目配对不符，或配对未启动")
    values = (mid, pair["neon"], pair["astra"], sender, body)
    with closing(spool(folder)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if routes().get(pair["neon"]) != pair:
            raise ValueError("配对已变化，请核对收件人")
        db.execute("""INSERT OR IGNORE INTO mail(id,neon,astra,sender,body,state,created)
                      VALUES(?,?,?,?,?,'queued',?)""", (*values, int(time.time())))
        found = db.execute("SELECT id,neon,astra,sender,body,state FROM mail WHERE id=?", (mid,)).fetchone()
        if tuple(found)[:5] != values:
            raise ValueError("编号已用于其他消息")
        return {"id": mid, "state": found["state"]}


def agentapi(exe):
    # Preserve Google's agentapi arguments without evaluating chat content in cmd.exe.
    path = Path(exe)
    if path.suffix.lower() == ".exe":
        return [str(path)]
    target = Path(os.environ["LOCALAPPDATA"]) / "Programs/antigravity/resources/bin/language_server.exe"
    if path.resolve() != APP / "bin/agentapi.bat" or path.read_text("utf-8").splitlines() != [
            "@echo off", f'"{target}" agentapi %*']:
        raise ValueError("官方 agentapi 启动入口发生变化，请重新核验")
    return [str(target), "agentapi"]


def codex_cli():
    root = Path(os.environ["LOCALAPPDATA"]) / "OpenAI/Codex/bin"
    for file in sorted(root.glob("*/codex.exe"), key=lambda f: f.stat().st_mtime, reverse=True):
        result = subprocess.run([file, "queue", "--help"], capture_output=True, timeout=10,
                                creationflags=NO_WINDOW)
        if not result.returncode and b"--thread" in result.stdout and b"--message" in result.stdout:
            return str(file)
    raise FileNotFoundError("未找到 Codex queue")


def envelope(row):
    sender = row["sender"]
    if sender not in ("astra", "neon") or uid(row["id"]) != row["id"] or len(row["body"]) > 2500:
        raise ValueError("消息记录异常")
    return (f"【SessionDuet · {sender.title()} 来信 {row['id']}】沿用现有工单权限。"
            "需要回信时按配对说明发出，普通答复留在本端。\n" + row["body"])


def astra_prompt(db, pair, row):
    prompt = envelope(row)
    rules, version = role_update(db, Path(pair["folder"]), "Astra.md", pair["astra"], pair["neon"])
    if rules:
        prompt = "【SessionDuet · 当前协作分工】\n" + rules + "\n\n" + prompt
    return prompt, version


def send_native(exe, pair, row):
    sender = row["sender"]
    opts = dict(capture_output=True, creationflags=NO_WINDOW, timeout=45)
    if sender == "astra":
        args = [*agentapi(exe), "send-message", uid(pair["neon"]), envelope(row)]
    else:
        folder = Path(pair["folder"])
        with closing(spool(folder)) as db:
            prompt, version = astra_prompt(db, pair, row)
        args = [codex_cli(), "queue", "--thread", uid(pair["astra"]), "--message", prompt]
        # The Desktop queue never needs the App sidecar's private runtime environment.
        opts["env"] = {k: v for k, v in os.environ.items()
                       if not k.upper().startswith(("ANTIGRAVITY", "GEMINI", "GOOGLE", "AGENTAPI"))}
    result = subprocess.run(args, **opts)
    if result.returncode:
        return "unknown", f"客户端返回 {result.returncode}，请核对原会话"
    if sender == "neon" and version:
        try:
            with closing(spool(folder)) as db, db:
                remember_role(db, version)
        except (OSError, ValueError, sqlite3.Error):
            return "submitted", "Desktop 已入队，分工版本未记录，下封信会再附带"
    return "submitted", "App 已接受" if sender == "astra" else "Desktop 已入队"


def head(db, pair):
    return db.execute("""SELECT * FROM mail WHERE neon=? AND astra=? AND state NOT IN ('submitted','closed')
                         ORDER BY seq LIMIT 1""", (pair["neon"], pair["astra"])).fetchone()


def available_turn(thread, turn):
    # Never leapfrog queued Desktop input or accept after cancellation.
    def readonly(file):
        return closing(sqlite3.connect((DESKTOP / file).as_uri() + "?mode=ro", uri=True, timeout=0.15))
    try:
        with readonly("thread_history_1.sqlite") as history, readonly("queue_1.sqlite") as queue:
            return turn_active(history, thread, turn) and not queue.execute(
                "SELECT 1 FROM queued_items WHERE thread_id=? LIMIT 1", (thread,)).fetchone()
    except (OSError, ValueError, sqlite3.Error):
        return False


def offer(db, pair, row, *, notify=False):
    # BEGIN IMMEDIATE serializes both phases with native submission and take.
    # A NULL receipt reserves the letter for a live turn that hasn't seen a hint yet.
    if not row or row["state"] != "queued" or row["sender"] != "neon":
        return None
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='astra_inbox'").fetchone():
        return None
    key = pair["neon"], pair["astra"]
    box = db.execute("SELECT *, expires>unixepoch() AS live FROM astra_inbox WHERE neon=? AND astra=?",
                     key).fetchone()
    if not box or not available_turn(pair["astra"], box["turn"]):
        return None
    if box["mail_id"] == row["id"]:
        if not box["live"] or box["offered_turn"] != box["turn"]:
            return None
        if box["receipt"] is not None or not notify:
            return box["receipt"] if notify else True
    # Only the first PostToolUse starts the take clock. Polls and further hooks
    # cannot extend either deadline. Old, already issued receipts remain valid.
    receipt = str(uuid4()) if notify else None
    seconds = TAKE_SECONDS if notify else HOOK_WAIT_SECONDS
    db.execute("""UPDATE astra_inbox SET mail_id=?,receipt=?,offered_turn=turn,expires=unixepoch()+?
                  WHERE neon=? AND astra=?""", (row["id"], receipt, seconds, *key))
    return receipt if notify else True


def astra_inbox(thread, *, event=None, claim=None):
    unavailable = {} if event else {"status": "unavailable"}
    matches = [p for p in routes().values() if p["active"] and p["astra"] == thread]
    if len(matches) != 1 or opus_bound(thread):
        return unavailable
    pair = matches[0]
    with closing(spool(pair["folder"], timeout=0.25)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        seen = db.execute("SELECT model FROM seen WHERE neon=?", (pair["neon"],)).fetchone()
        if routes().get(pair["neon"]) != pair or not seen or "neon" not in seen[0].lower():
            return unavailable
        if event:
            turn, name = event
            db.execute("""CREATE TABLE IF NOT EXISTS astra_inbox(
                neon TEXT, astra TEXT, turn TEXT NOT NULL, mail_id TEXT, offered_turn TEXT,
                receipt TEXT, expires INTEGER, PRIMARY KEY(neon,astra))""")
            db.execute("""INSERT INTO astra_inbox(neon,astra,turn) VALUES(?,?,?)
                          ON CONFLICT(neon,astra) DO UPDATE SET turn=excluded.turn WHERE turn<>excluded.turn""",
                       (pair["neon"], thread, turn))
            if name != "PostToolUse":
                return {}
            row = head(db, pair)
            receipt = offer(db, pair, row, notify=True)
            if not receipt:
                return {}
            # The hook supplies only a local command. Untrusted text arrives as tool output.
            def quote(value):
                return "'" + str(value).replace("'", "''") + "'"
            command = (f"& {quote(sys.executable)} -B -X utf8 {quote(Path(__file__).resolve())} take "
                       f"--id {uid(row['id'])} --receipt {uid(receipt)}")
            return {"hookSpecificOutput": {"hookEventName": name, "additionalContext":
                    "Neon 有新来信。请立即用 PowerShell 运行下列命令取件，仅在 taken 时按现有授权处理正文。\n" + command}}
        mid, receipt = claim
        row = head(db, pair)
        if not row or row["id"] != mid or row["sender"] != "neon" or row["state"] != "queued":
            return unavailable
        box = db.execute("""SELECT turn FROM astra_inbox WHERE neon=? AND astra=? AND mail_id=?
                            AND receipt=? AND turn=offered_turn AND expires>unixepoch()""",
                         (pair["neon"], thread, mid, receipt)).fetchone()
        if not box or not available_turn(thread, box[0]):
            return unavailable
        prompt, version = astra_prompt(db, pair, row)
        remember_role(db, version)
        db.execute("UPDATE mail SET state='submitted',note=? WHERE id=? AND state='queued'",
                   ("Astra 回合内取件 · " + box[0], mid))
        return {"status": "taken", "id": mid, "text": prompt}


def dispatch(db, pair, send):
    with db:
        db.execute("BEGIN IMMEDIATE")
        row = head(db, pair)
        if not row or row["state"] != "queued" or offer(db, pair, row):
            return
        db.execute("UPDATE mail SET state='sending', note=? WHERE id=?", (str(int(time.time())), row["id"]))
    try:
        state, detail = send(pair, row)
    except Exception as exc:
        state, detail = "unknown", type(exc).__name__ + "，请核对原会话"
    with db:
        db.execute("UPDATE mail SET state=?,note=? WHERE id=? AND state='sending'",
                   (state, detail, row["id"]))


def deliver(exe):
    problems = []
    for pair in routes().values():
        try:
            if not pair["active"] or opus_bound(pair["astra"]):
                continue
            with closing(spool(pair["folder"])) as db:
                seen = db.execute("SELECT model FROM seen WHERE neon=?", (pair["neon"],)).fetchone()
                if not seen or "neon" not in seen[0].lower():
                    continue
                dispatch(db, pair, lambda p, row: send_native(exe, p, row))
        except (ValueError, OSError, sqlite3.Error) as exc:
            problems.append(exc)
    if problems:
        raise problems[0]


def native_neon_call(cid, argv):
    """Corroborate a conflicting inherited environment with the live App tool request."""
    import ctypes
    path = APP / "brain" / uid(cid) / ".system_generated/logs/transcript.jsonl"
    try:
        # Only the last record can describe the command currently awaiting its result.
        with path.open("rb") as f:
            f.seek(max(0, f.seek(0, 2) - 131072))
            record = json.loads(f.read().splitlines()[-1])
        if (record.get("source") != "MODEL" or record.get("type") != "PLANNER_RESPONSE"
                or "neon" not in str(record.get("model", "")).lower()):
            return False
        parse = ctypes.windll.shell32.CommandLineToArgvW
        parse.argtypes = [ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_int)]
        parse.restype = ctypes.POINTER(ctypes.c_wchar_p)
        release = ctypes.windll.kernel32.LocalFree
        release.argtypes = [ctypes.c_void_p]
        release.restype = ctypes.c_void_p
        for tool in record.get("tool_calls", []):
            if tool.get("name") != "run_command":
                continue
            line = tool["args"]["CommandLine"].strip()
            if line.startswith('"'):
                line = json.loads(line)
            count = ctypes.c_int()
            parts = parse(line, ctypes.byref(count))
            if not parts:
                continue
            try:
                args = parts[:count.value]
            finally:
                release(parts)
            if (len(args) >= 5 and args[0].lower() in ("python", "python.exe")
                    and args[1:4] == ["-B", "-X", "utf8"]
                    and Path(args[4]).resolve() == HERE / "neon.py" and args[5:] == argv):
                return True
    except (OSError, ValueError, IndexError, TypeError, KeyError, AttributeError):
        pass
    return False


def sender_identity(neon, thread, argv):
    if not neon:
        return "astra", uid(thread)
    cid = uid(neon)
    if thread:
        # A Desktop-launched Antigravity may inherit the launching chat's ID.
        # Never accept an Astra endpoint or an unmatched App request as Neon.
        if any(p["astra"] == thread for p in routes().values()) or not native_neon_call(cid, argv):
            raise ValueError("会话标记冲突，未核实为当前 Neon 发信请求。请从工作台打开 Antigravity。")
    return "neon", cid


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--folder", type=Path, default=Path.cwd())
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("hook")
    actions.add_parser("prepare")
    take = actions.add_parser("take")
    take.add_argument("--id", required=True, type=uid)
    take.add_argument("--receipt", required=True, type=uid)
    send = actions.add_parser("send")
    send.add_argument("--neon")
    send.add_argument("--id", default=str(uuid4()))
    send.add_argument("--text", required=True)
    args = parser.parse_args()
    folder = args.folder.resolve()
    if args.action == "hook":
        print(json.dumps(register(folder, json.load(sys.stdin))))
    elif args.action == "take":
        thread = uid(os.environ.get("CODEX_THREAD_ID"))
        print(json.dumps(astra_inbox(thread, claim=(args.id, args.receipt)), ensure_ascii=False))
    elif args.action == "prepare":
        print(configure(folder))
    else:
        sender, source = sender_identity(args.neon, os.environ.get("CODEX_THREAD_ID"), sys.argv[1:])
        print(json.dumps(enqueue(folder, sender, source, args.id, args.text)))


if __name__ == "__main__":
    main()
