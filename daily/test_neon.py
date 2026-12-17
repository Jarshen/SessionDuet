from contextlib import closing
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import patch
from uuid import uuid4

import neon as n
import neon_install


def fresh():
    return str(uuid4())


class Pair(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name).resolve() / "配对 工作区"
        self.folder.mkdir()
        self.neon, self.astra = fresh(), fresh()
        self.pair = dict(folder=str(self.folder), astra=self.astra, neon=self.neon, active=True)
        patcher = patch.multiple(n, REGISTRY=self.folder / "routes.json",
                                 OPUS=self.folder / "no-opus.sqlite", APP=self.folder / "App")
        patcher.start()
        self.addCleanup(patcher.stop)
        n.configure(self.folder)
        n.REGISTRY.write_text(json.dumps({self.neon:self.pair}), "utf-8")
        self.db = n.spool(self.folder)
        self.addCleanup(self.db.close)
        self.event = dict(conversationId=self.neon, rootConversationId=self.neon,
                          workspacePaths=[str(self.folder)], hookEventName="PreInvocation",
                          transcriptPath=str(n.APP / "brain" / self.neon / ".system_generated/logs/transcript.jsonl"),
                          modelName="gemini-4-neon-high", lastUserInput="not stored")

    def send(self, body="试样", mid=None, sender="neon"):
        return n.enqueue(self.folder, sender, self.pair[sender], mid or fresh(), body)

    def test_registration(self):
        for bad in [dict(rootConversationId=fresh()), dict(workspacePaths=[]), dict(transcriptPath="cli")]:
            self.assertEqual(n.register(self.folder, self.event | bad), {})
        self.assertEqual(self.db.execute("select count(*) from seen").fetchone()[0], 0)
        result = n.register(self.folder, self.event)
        self.assertIn(self.neon, result["injectSteps"][0]["systemMessage"]["systemMessage"])
        self.assertNotIn("not stored", str(list(self.db.iterdump())))

    def test_project_is_configuration_only_and_existing_overrides_are_local(self):
        import workspace
        folder = self.folder / "不同的 项目"
        folder.mkdir()
        workspace.prepare(folder)
        self.assertEqual({item.name for item in folder.iterdir()}, {".agents", ".ccbridge"})
        for name in ("Astra.md", "GEMINI.md"):
            (folder/name).write_bytes(b"custom scoped text")
        workspace.prepare(folder)
        for name in ("Astra.md", "GEMINI.md"):
            text, _ = n.role_text(folder, name)
            self.assertIn(str(folder/name), text)
            self.assertIn(n.RULES.read_text("utf-8-sig").strip(), text)
            self.assertNotIn("custom scoped text", text)
            self.assertEqual((folder/name).read_bytes(), b"custom scoped text")

    def test_real_hook_uses_shared_rules_and_refreshes_on_change(self):
        import subprocess
        import shutil
        bridge = self.folder.parent / "isolated"
        (bridge/"data/neon").mkdir(parents=True)
        for name in ("neon.py","pair_context.py","neon_install.py","zeroqueue.py","协作规则.md"):
            shutil.copy(n.HERE/name,bridge)
        shutil.copytree(n.ROLES,bridge/"neon-preset")
        registry=bridge/"data/neon/routes.json"
        event = self.event | {"transcriptPath": str(Path.home()/".gemini/antigravity/brain"/
                                                    self.neon/".system_generated/logs/transcript.jsonl")}
        hook = json.loads((self.folder/".agents/hooks.json").read_text("utf8"))
        command = hook["ccbridge-neon"]["PreInvocation"][0]["command"].replace(str(n.HERE/"neon.py"),str(bridge/"neon.py"))
        def call():
            result = subprocess.run(command, input=json.dumps(event), capture_output=True,
                                    text=True, timeout=6, check=True)
            return json.loads(result.stdout)["injectSteps"][0]["systemMessage"]["systemMessage"]
        unpaired=call()
        self.assertNotIn(n.RULES.read_text("utf-8-sig").strip(),unpaired)
        self.assertNotIn("send_to_astra",unpaired)
        registry.write_bytes(n.REGISTRY.read_bytes())
        self.assertIn(n.RULES.read_text("utf-8-sig").strip(), call())
        self.assertNotIn(n.RULES.read_text("utf-8-sig").strip(), call())
        (self.folder/"GEMINI.md").write_text("项目补充", "utf8")
        self.assertIn(str(self.folder/"GEMINI.md"), call())
        self.assertNotIn(n.RULES.read_text("utf-8-sig").strip(), call())

    def test_central_rule_changes_and_partner_switch(self):
        def call():
            return n.register(self.folder,self.event)["injectSteps"][0]["systemMessage"]["systemMessage"]
        rules = self.folder/"shared.md"
        with patch.object(n, "RULES", rules):
            rules.write_text("甲版", "utf8")
            self.assertIn("甲版", call())
            self.assertNotIn("甲版", call())
            rules.write_text("乙版", "utf8")
            self.assertIn("乙版", call())
            self.assertNotIn("乙版", call())
            n.REGISTRY.write_text(json.dumps({self.neon:self.pair | {"astra":fresh()}}), "utf8")
            self.assertIn("乙版", call())
            self.assertNotIn("乙版", str(n.register(self.folder,self.event | {"modelName":"flash"})))
        self.assertEqual(self.db.execute("SELECT count(*) FROM mail").fetchone()[0], 0)

    def test_astra_rules_once_after_acceptance_then_on_change(self):
        n.register(self.folder,self.event)
        with patch.object(n,"codex_cli",return_value="codex.exe"), patch.object(n.subprocess,"run") as run:
            def submit(code=0, pair=None):
                run.return_value.returncode=code
                row=dict(sender="neon",body="实际正文",id=fresh())
                n.send_native("agentapi.exe",pair or self.pair,row)
                prompt=run.call_args.args[0][-1]
                self.assertTrue(prompt.endswith(row["body"]))
                return prompt
            self.assertIn(n.RULES.read_text("utf-8-sig").strip(),submit(1))
            first=submit()
            self.assertIn(n.RULES.read_text("utf-8-sig").strip(),first)
            self.assertIn(f'--folder "{self.folder}"',first)
            self.assertEqual(first.count("--folder "), 1)
            self.assertNotIn(n.RULES.read_text("utf-8-sig").strip(),submit())
            (self.folder/"Astra.md").write_text("新增本地要求","utf8")
            self.assertIn(str(self.folder/"Astra.md"),submit())
            self.assertNotIn(n.RULES.read_text("utf-8-sig").strip(),submit())
            self.assertIn(n.RULES.read_text("utf-8-sig").strip(),submit(pair=self.pair | {"astra":fresh()}))
            self.assertIn(n.RULES.read_text("utf-8-sig").strip(),submit(pair=self.pair | {"neon":fresh()}))

    def test_mcp_scope(self):
        from neon_mcp import request
        def call(**extra):
            args = dict(conversation_id=self.neon, text="仅发给 Astra", message_id=mid)
            return request(self.folder, "tools/call", {"name":"send_to_astra", "arguments":args | extra})
        mid = fresh()
        self.assertTrue(call()["isError"])
        n.register(self.folder, self.event)
        self.assertTrue(call(destination="other")["isError"])
        self.assertTrue(call(conversation_id=fresh())["isError"])
        self.assertEqual(call(), call())
        self.assertEqual(self.db.execute("select count(*) from mail").fetchone()[0], 1)
        with self.assertRaises(ValueError):
            request(self.folder, "tools/call", {"name":"run_command"})

    def test_mcp_handshake(self):
        import subprocess
        cfg = json.loads((self.folder / ".agents/mcp_config.json").read_text("utf8"))["mcpServers"]["ccbridge"]
        data = [{"id":1, "method":"initialize", "params":{"protocolVersion":"2025-06-18"}},
                {"method":"notifications/initialized"}, {"id":2, "method":"tools/list"}]
        proc = subprocess.run([cfg["command"], *cfg["args"]], capture_output=True, text=True,
                              input="".join(json.dumps(item) + "\n" for item in data), timeout=6, check=True)
        start, tools = map(json.loads, proc.stdout.splitlines())
        self.assertEqual(start["result"]["protocolVersion"], "2025-06-18")
        self.assertEqual([t["name"] for t in tools["result"]["tools"]], ["send_to_astra"])

    @unittest.skipUnless(os.name == "nt", "Antigravity App Windows")
    def test_inherited_launch_id(self):
        log = Path(self.event["transcriptPath"])
        log.parent.mkdir(parents=True)
        launch = fresh()
        body = "中文测试 A71：47 加 8 等于 55。"
        args = ["send", "--neon", self.neon, "--text", body]
        cmd = f'python -B -X utf8 "{n.HERE / "neon.py"}" send --neon {self.neon} --text "{body}"'
        call = dict(name="run_command", args={"CommandLine":json.dumps(cmd)})
        record = dict(source="MODEL", type="PLANNER_RESPONSE", model="gemini-4-neon-xhigh", tool_calls=[call])
        log.write_text(json.dumps(record) + "\n", "utf8")
        self.assertEqual(n.sender_identity(self.neon, launch, args), ("neon", self.neon))
        self.assertEqual(n.sender_identity(None, self.astra, []), ("astra", self.astra))
        with self.assertRaises(ValueError):
            n.sender_identity(self.neon, self.astra, args)
        with self.assertRaises(ValueError):
            n.sender_identity(self.neon, launch, args[:-1] + ["different"])
        with log.open("a", encoding="utf8") as f:
            f.write('{"type":"GENERIC","status":"DONE"}\n')
        with self.assertRaises(ValueError):
            n.sender_identity(self.neon, launch, args)

    def test_bind(self):
        n.register(self.folder, self.event)
        n.REGISTRY.write_text("{}", "utf-8")
        with patch.object(n, "desktop_sessions", return_value=[dict(id=self.astra, cwd=str(self.folder))]):
            with self.assertRaises(ValueError):
                n.bind(self.folder, fresh(), self.astra)
            with patch.object(n, "opus_bound", return_value=True), self.assertRaises(ValueError):
                n.bind(self.folder, self.neon, self.astra)
            n.bind(self.folder, self.neon, self.astra)
            self.assertEqual(n.routes()[self.neon], self.pair)

    def test_cross_directory_bind_delivery_and_revalidation(self):
        import sqlite3
        import catalog
        import workspace
        project = self.folder / "modules" / "报表导出"
        project.mkdir(parents=True)
        n.configure(project)
        n.register(project, self.event | {"workspacePaths":[str(project)]})
        n.REGISTRY.write_text("{}", "utf-8")
        index = self.folder / "sessions.sqlite"
        local, elsewhere, archived, agent, busy = [fresh() for _ in range(5)]
        other = str(self.folder.parent/"其他项目")
        with closing(sqlite3.connect(index)) as db, db:
            db.execute("CREATE TABLE threads(id,title,cwd,source,archived,agent_role,updated_at)")
            db.executemany("INSERT INTO threads VALUES(?,?,?,'desktop',?,?,?)",[
                (local,'同名',str(project),0,None,0),(self.astra,'根目录',str(self.folder),0,None,1),
                (elsewhere,'同名',other,0,None,3),(archived,'归档',other,1,None,4),
                (agent,'子代理',other,0,'worker',5),(busy,'占用',other,0,None,6)])
        with patch.object(catalog, "default_paths", return_value={"desktop":index}):
            taken = fresh()
            n.REGISTRY.write_text(json.dumps({taken:dict(neon=taken,astra=busy,folder=other,active=False)}),"utf8")
            choices=workspace.sessions(project)
            self.assertEqual([s['id'] for s in choices['astra']], [local,self.astra,elsewhere])
            for sid in (busy,archived,agent):
                with self.assertRaises(ValueError):
                    n.bind(project,self.neon,sid,astra_cwd=other)
            n.bind(project,self.neon,self.astra,astra_cwd=str(self.folder))
            pair=n.routes()[self.neon]
            self.assertEqual(pair["folder"],str(project))
            self.assertEqual(pair["astra_cwd"],str(self.folder))
            with self.assertRaisesRegex(ValueError,"工作目录"):
                n.bind(project,self.neon,elsewhere,replace=pair,astra_cwd=str(self.folder))
            self.assertEqual(n.routes()[self.neon],pair)
            with closing(n.spool(project)) as spool:
                for sender in ("astra","neon"):
                    letter=n.enqueue(project,sender,pair[sender],fresh(),"跨目录消息")
                    with patch.object(n, "codex_cli",return_value="codex.exe"),patch.object(n.subprocess,"run") as run:
                        run.return_value.returncode=0
                        n.deliver("agentapi.exe")
                        argv=run.call_args.args[0]
                        self.assertIn(pair["neon" if sender=="astra" else "astra"],argv)
                        if sender=="neon":
                            self.assertIn(f'--folder "{project}"',argv[-1])
                    self.assertEqual(spool.execute("SELECT state FROM mail WHERE id=?",(letter["id"],)).fetchone()[0],"submitted")
            self.assertEqual(self.db.execute("SELECT COUNT(*) FROM mail").fetchone()[0],0)
            n.bind(project,self.neon,elsewhere,astra_cwd=other,replace=pair)
            with self.assertRaises(ValueError):
                n.enqueue(project,"astra",self.astra,fresh(),"旧会话不能发送")
            self.assertEqual(n.routes()[self.neon]["astra"],elsewhere)

    def register_other(self,cid):
        n.register(self.folder, self.event | dict(conversationId=cid, rootConversationId=cid,
                   transcriptPath=self.event["transcriptPath"].replace(self.neon,cid)))

    def test_shared_folder_independent_pairs_and_history(self):
        import workspace as w
        n.register(self.folder, self.event)
        other, partner, third, spare = (fresh() for _ in range(4))
        self.register_other(other)
        neons = [self.neon, other]
        targets = [self.astra, partner, third]
        candidates = [dict(id=t,cwd=str(self.folder),title="测试") for t in targets]
        prefs = self.folder / "prefs.json"
        original = w.neon_key(self.folder)
        prefs.write_text(json.dumps(dict(last=original,labels={original:"原组"},recent=[str(self.folder)])))
        with patch.object(n,"desktop_sessions",return_value=candidates), patch.object(w,"PREFS",prefs):
            app = w.Workspace()
            def act(action,key,expected,**extra):
                return app.handle(action,dict(key=key,expected=expected,**extra))
            def snap(key):
                return app.handle("snapshot",dict(key=key))
            self.assertEqual(snap("")["selected"]["name"],"原组")
            (self.folder/"note.md").write_text("只属于原信",encoding="utf8")
            first = self.send("note.md")["id"]
            n.dispatch(self.db,self.pair,lambda *_: ("unknown","check"))
            opts = act("candidates",original,self.pair,additional=True)
            self.assertEqual([s["id"] for s in opts["neon"]],[other])
            self.assertEqual([s["id"] for s in opts["astra"]],targets[1:])
            second = act("add-pair",original,self.pair,neon=other,astra=partner)
            pair = n.routes()[other]
            self.assertNotEqual(second,original)
            self.assertEqual(len(snap(second)["projects"]),2)
            self.assertFalse(snap(second)["items"])
            value="Astra 主持，只比较"
            act("set-brief",original,self.pair,previous=None,text=value)
            self.assertIsNone(act("get-brief",second,pair))
            with self.assertRaises(ValueError):
                act("set-brief",original,self.pair,previous=None,text="旧窗口")
            with self.assertRaises(ValueError):
                act("set-brief",second,pair,previous=None,text="长"*361)
            self.assertIn(value,str(n.register(self.folder,self.event)))
            self.assertNotIn(value,str(n.register(self.folder,self.event)))
            row=dict(sender="neon",id=fresh(),body="正文")
            prompt,v=n.astra_prompt(self.db,self.pair,row)
            self.assertIn(value,prompt)
            self.assertNotIn(value,n.astra_prompt(self.db,pair,row)[0])
            with self.db:
                n.remember_role(self.db,v)
            self.assertNotIn(value,n.astra_prompt(self.db,self.pair,row)[0])
            act("set-brief",original,self.pair,previous=value,text="")
            self.assertIn("已清除",n.astra_prompt(self.db,self.pair,row)[0])
            for action in ("settle","file"):
                with self.assertRaises(ValueError):
                    act(action,second,pair,id=first,file="note.md")
            self.assertEqual(act("file",original,self.pair,id=first,file="note.md"),"只属于原信")
            self.assertEqual(snap(original)["items"][0]["state"],"unknown")
            with self.assertRaisesRegex(ValueError,"未决"):
                act("disconnect",original,self.pair)
            msg = n.enqueue(self.folder,"neon",other,fresh(),"仅第二组")["id"]
            with patch.object(n,"send_native",return_value=("submitted","ok")) as send:
                n.deliver("mock")
                self.assertEqual(send.call_count,1)
                self.assertEqual(send.call_args.args[1],pair)
                self.assertEqual(send.call_args.args[2]["id"],msg)
            self.assertEqual([r["id"] for r in snap(original)["items"]],[first])
            act("label",second,pair,label="第二组")
            act("toggle",second,pair)
            paused = n.routes()[other]
            self.assertFalse(paused["active"])
            self.assertEqual(n.routes()[self.neon],self.pair)
            self.register_other(spare)
            for left,right in [(other,third),(self.neon,third),(spare,partner)]:
                with self.assertRaises(ValueError):
                    n.bind(self.folder,left,right)
            with self.assertRaises(ValueError):
                n.enqueue(self.folder,"astra",partner,fresh(),"暂停")
            with self.assertRaises(ValueError):
                act("bind",second,paused,neon=other,astra=self.astra)
            with self.assertRaises(ValueError):
                act("disconnect",second,pair)
            self.assertEqual(act("bind",second,paused,neon=other,astra=third),second)
            after = snap(second)
            self.assertFalse(after["selected"]["pair"]["active"])
            self.assertEqual(after["selected"]["name"],"第二组")
            self.assertEqual([(r["id"],r["old"]) for r in after["items"]],[(msg,True)])
            act("disconnect",second,n.routes()[other])
            self.assertEqual(list(n.routes()),[self.neon])
            self.assertEqual(snap(second)["items"][0]["id"],msg)
            self.assertEqual(act("bind",second,None,neon=other,astra=partner),second)
            self.assertFalse(snap(second)["items"][0]["old"])
            self.assertEqual(snap(original)["selected"]["name"],"原组")
            self.assertEqual(set(n.routes()),set(neons))

    def test_same_folder_two_way_and_hook_isolation(self):
        self.live_turn()
        other, partner = fresh(), fresh()
        self.register_other(other)
        with patch.object(n,"desktop_sessions",return_value=[dict(id=partner,cwd=str(self.folder))]):
            pair = n.bind(self.folder,other,partner)
        first = self.send()["id"]
        second = n.enqueue(self.folder,"neon",other,fresh(),"second")["id"]
        cmd = n.astra_inbox(self.astra,event=(self.turn,"PostToolUse"))["hookSpecificOutput"]["additionalContext"]
        receipt = cmd.split()[-1]
        self.assertEqual(n.astra_inbox(partner,claim=(first,receipt)),{"status":"unavailable"})
        self.assertEqual(n.astra_inbox(self.astra,claim=(second,receipt)),{"status":"unavailable"})
        with patch.object(n,"codex_cli",return_value="codex.exe"),patch.object(n.subprocess,"run") as run:
            run.return_value.returncode=0
            n.deliver("agentapi.exe")
            self.assertEqual(run.call_count,1)
            self.assertEqual(run.call_args.args[0][3],partner)
            self.assertIn(second,run.call_args.args[0][-1])
            self.assertEqual(n.astra_inbox(self.astra,claim=(first,receipt))["status"],"taken")
            for route in [pair,self.pair]:
                mid = n.enqueue(self.folder,"astra",route["astra"],fresh(),"back")["id"]
                n.deliver("agentapi.exe")
                args = run.call_args.args[0]
                self.assertEqual(args[2],route["neon"])
                self.assertIn(mid,args[-1])

    def test_endpoint_limit_and_retry(self):
        mid = fresh()
        self.assertEqual(self.send(mid=mid), self.send(mid=mid))
        for text in ["", "x"*2501, "other"]:
            with self.assertRaises(ValueError):
                self.send(body=text, mid=mid)
        with self.assertRaises(ValueError):
            n.enqueue(self.folder, "astra", fresh(), fresh(), "wrong")
        self.assertEqual(self.db.execute("select count(*) from mail").fetchone()[0], 1)

    def test_both_ways(self):
        n.register(self.folder, self.event)
        text = '试样 "a" & %TEMP% | ^ $ ;\n回信'
        one, two = self.send(text), self.send(text, sender="astra")
        with patch.object(n, "codex_cli", return_value="codex.exe"), patch.object(n.subprocess, "run") as run:
            run.return_value.returncode = 0
            n.deliver("agentapi.exe")
            n.deliver("agentapi.exe")
            n.deliver("agentapi.exe")
            self.assertEqual(run.call_count, 2)
            a, b = [call.args[0] for call in run.call_args_list]
            self.assertEqual(a[:-1], ["codex.exe","queue","--thread",self.astra,"--message"])
            self.assertEqual(b[:-1], ["agentapi.exe","send-message",self.neon])
            for call, msg in [(a, one), (b, two)]:
                self.assertIn(msg["id"], call[-1])
                self.assertTrue(call[-1].endswith(text))
            self.assertEqual(self.send(text, one["id"])["state"], "submitted")

    def test_wrong_model_or_opus(self):
        self.send()
        with patch.object(n, "send_native") as send:
            n.deliver("x")
            n.register(self.folder, self.event | dict(modelName="flash"))
            n.deliver("x")
            n.register(self.folder, self.event)
            with patch.object(n, "opus_bound", return_value=True):
                n.deliver("x")
            send.assert_not_called()

    def live_turn(self):
        n.register(self.folder, self.event)
        profile = patch.object(n, "DESKTOP", self.folder)
        profile.start()
        self.addCleanup(profile.stop)
        self.turn = fresh()
        self.history = n.sqlite3.connect(self.folder / "thread_history_1.sqlite")
        self.queue = n.sqlite3.connect(self.folder / "queue_1.sqlite")
        self.addCleanup(self.history.close)
        self.addCleanup(self.queue.close)
        with self.history, self.queue:
            self.history.execute("CREATE TABLE thread_turns(thread_id,turn_id,status,rollout_ordinal)")
            self.history.execute("INSERT INTO thread_turns VALUES(?,?,'inProgress',1)", (self.astra,self.turn))
            self.queue.execute("CREATE TABLE queued_items(thread_id)")
        self.assertEqual(n.astra_inbox(self.astra, event=(self.turn,"PreToolUse")), {})

    def test_hook_and_take_commands_cross_folder(self):
        import shutil
        import subprocess
        import sys
        self.live_turn()
        # Run a separate copy of both entry points, with no access to live routes.
        bridge = self.folder.parent / "本机 桥"
        (bridge/"data/neon").mkdir(parents=True)
        for filename in ("inbox.py","storage.py","pair_context.py","neon.py","neon_install.py","zeroqueue.py","协作规则.md"):
            shutil.copy(n.HERE/filename, bridge)
        shutil.copytree(n.ROLES, bridge/"neon-preset")
        pair = self.pair | {"astra_cwd":str(self.folder.parent)}
        (bridge/"data/neon/routes.json").write_text(json.dumps({self.neon:pair}), "utf8")
        env = dict(os.environ, CODEX_HOME=str(self.folder), CODEX_THREAD_ID=self.astra)
        env.pop("DAILY_BRIDGE_STORE",None)
        def run(args, data=None):
            return json.loads(subprocess.run(args, env=env, cwd=self.folder.parent, capture_output=True,
                    input=json.dumps(data).encode(), check=True, timeout=6).stdout)
        hook = [sys.executable,"-B",str(bridge/"inbox.py"),"tool-hook"]
        event = dict(session_id=self.astra,turn_id=self.turn,hook_event_name="PostToolUse")
        with self.db:
            self.db.execute("DROP TABLE astra_inbox")
        self.assertEqual(run(hook,event | {"hook_event_name":"PreToolUse"}), {})
        mid = self.send("私有正文 & $x")["id"]
        n.dispatch(self.db,self.pair,lambda *_: self.fail("native won before hook"))
        for bad in ({"agent_id":fresh()},{"session_id":fresh()}):
            self.assertEqual(run(hook,event | bad), {})
        context = run(hook,event)["hookSpecificOutput"]["additionalContext"]
        self.assertNotIn("私有正文", context)
        self.assertIn(mid,context)
        command = context.splitlines()[-1]
        self.assertIn(str(bridge/"neon.py"),command)
        args = ["pwsh","-NoProfile","-NonInteractive","-Command",command]
        result = run(args)
        self.assertEqual(result["status"],"taken")
        self.assertTrue(result["text"].endswith("私有正文 & $x"))
        self.assertIn(f'--folder "{self.folder}"',result["text"])
        self.assertEqual(run(args),{"status":"unavailable"})
        self.assertEqual(run(hook,event),{})
        n.dispatch(self.db,self.pair,lambda *_: self.fail("duplicate native delivery"))
        self.assertIn(self.turn,self.db.execute("SELECT note FROM mail WHERE id=?",(mid,)).fetchone()[0])

    def test_long_thinking_does_not_consume_take_time(self):
        self.live_turn()
        mid = self.send()["id"]
        def poll():
            n.dispatch(self.db,self.pair,lambda *_: self.fail("premature native delivery"))
        def clock():
            return tuple(self.db.execute("SELECT receipt,expires-unixepoch() FROM astra_inbox").fetchone())
        def elapse(seconds):
            with self.db:
                self.db.execute("UPDATE astra_inbox SET expires=expires-?",(seconds,))
        def hint():
            result = n.astra_inbox(self.astra,event=(self.turn,"PostToolUse"))
            return result["hookSpecificOutput"]["additionalContext"].split()[-1]
        poll()
        self.assertIsNone(clock()[0])
        self.assertIn(clock()[1],(299,300))
        elapse(145)
        poll()
        n.astra_inbox(self.astra,event=(self.turn,"PreToolUse"))
        self.assertIn(clock()[1],(154,155))
        token = hint()
        self.assertIn(clock()[1],(44,45))
        elapse(11)
        poll()
        self.assertEqual(hint(),token)
        self.assertIn(clock()[1],(33,34))
        self.assertEqual(n.astra_inbox(self.astra,claim=(mid,token))["status"],"taken")
        poll()

    def test_no_hook_or_turn_end_releases_reservation_once(self):
        self.live_turn()
        sent = []
        def poll():
            def native(pair, row):
                sent.append(row["id"])
                return "submitted","ok"
            n.dispatch(self.db,self.pair,native)
        one = self.send()["id"]
        poll()
        self.assertEqual(sent,[])
        with self.db:
            self.db.execute("UPDATE astra_inbox SET expires=unixepoch()")
        self.assertEqual(n.astra_inbox(self.astra,event=(self.turn,"PostToolUse")), {})
        poll()
        two = self.send()["id"]
        poll()
        self.assertEqual(sent,[one])
        with self.history:
            self.history.execute("UPDATE thread_turns SET status='completed'")
        poll()
        poll()
        self.assertEqual(sent,[one,two])

    def test_offer_fallback_and_scope(self):
        self.live_turn()
        sent = []
        def native(pair, row):
            sent.append(row["id"])
            return "submitted","ok"
        def post():
            return n.astra_inbox(self.astra,event=(self.turn,"PostToolUse"))
        mid = self.send()["id"]
        receipt = post()["hookSpecificOutput"]["additionalContext"].split()[-1]
        claim = mid,receipt
        self.assertEqual(n.astra_inbox(fresh(),claim=claim),{"status":"unavailable"})
        self.assertEqual(n.astra_inbox(self.astra,claim=(mid,fresh())),{"status":"unavailable"})
        with patch.object(n,"opus_bound",return_value=True):
            self.assertEqual(n.astra_inbox(self.astra,claim=claim),{"status":"unavailable"})
        with patch.object(n,"routes",return_value={self.neon:self.pair | {"active":False}}):
            self.assertEqual(n.astra_inbox(self.astra,claim=claim),{"status":"unavailable"})
        with self.db:
            self.db.execute("UPDATE astra_inbox SET expires=unixepoch()")
        self.assertEqual(post(),{})
        self.assertEqual(n.astra_inbox(self.astra,claim=claim),{"status":"unavailable"})
        n.dispatch(self.db,self.pair,native)
        second = self.send()["id"]
        with self.queue:
            self.queue.execute("INSERT INTO queued_items VALUES(?)",(self.astra,))
        self.assertEqual(post(),{})
        n.dispatch(self.db,self.pair,native)
        with self.queue:
            self.queue.execute("DELETE FROM queued_items")
        third = self.send()["id"]
        token = post()["hookSpecificOutput"]["additionalContext"].split()[-1]
        with self.history:
            self.history.execute("UPDATE thread_turns SET status='completed'")
        self.assertEqual(n.astra_inbox(self.astra,claim=(third,token)),{"status":"unavailable"})
        n.dispatch(self.db,self.pair,native)
        self.assertEqual(sent,[mid,second,third])

    def test_hook_take_races_dispatch_and_other_take(self):
        from concurrent.futures import ThreadPoolExecutor
        self.live_turn()
        def dispatch():
            with closing(n.spool(self.folder)) as db:
                n.dispatch(db,self.pair,lambda *_: self.fail("duplicate delivery"))
        with ThreadPoolExecutor(max_workers=3) as pool:
            for i in range(5):
                mid = self.send()["id"]
                info = n.astra_inbox(self.astra,event=(self.turn,"PostToolUse"))
                claim = mid,info["hookSpecificOutput"]["additionalContext"].split()[-1]
                jobs = [pool.submit(n.astra_inbox,self.astra,claim=claim) for _ in range(2)]
                pool.submit(dispatch).result()
                results = [job.result() for job in jobs]
                self.assertCountEqual([r["status"] for r in results],["taken","unavailable"])
                self.assertEqual(any(n.RULES.read_text("utf-8-sig").strip() in r.get("text","") for r in results),i==0)

    def test_concurrent(self):
        self.send()
        busy = threading.Event()
        release = threading.Event()
        calls = []
        def slow(*args):
            calls.append(1)
            busy.set()
            release.wait(3)
            return "submitted", "ok"
        def worker():
            with closing(n.spool(self.folder)) as other:
                n.dispatch(other, self.pair, slow)
        t = threading.Thread(target=worker)
        t.start()
        self.assertTrue(busy.wait(3))
        n.dispatch(self.db, self.pair, slow)
        release.set()
        t.join()
        self.assertEqual(calls, [1])

    def test_disconnect(self):
        self.send()
        with self.assertRaises(ValueError):
            n.disconnect(self.folder, self.pair)
        n.dispatch(self.db, self.pair, lambda *args: ("submitted", "ok"))
        n.disconnect(self.folder, self.pair)
        self.assertFalse(n.routes())
        with self.assertRaises(ValueError):
            self.send()

    def test_ambiguous(self):
        self.send()
        self.send(sender="astra")
        def timeout(*args):
            raise TimeoutError()
        n.dispatch(self.db, self.pair, timeout)
        calls=[]
        n.dispatch(self.db, self.pair, lambda *args: calls.append(1))
        self.assertEqual(calls, [])
        self.assertEqual([x[0] for x in self.db.execute("select state from mail order by seq")],
                         ["unknown", "queued"])
        self.db.execute("update mail set state='closed' where state='unknown'")
        self.db.commit()
        n.dispatch(self.db, self.pair, lambda *args: ("submitted", "ok"))
        self.assertEqual(self.db.execute("select state from mail order by seq desc").fetchone()[0], "submitted")

    def test_install_merge(self):
        c = self.folder / "config"
        c.mkdir()
        (c / "config.json").write_text('{"other":42,"sidecars":{"friends":{"enabled":true}}}', "utf-8")
        for state in (True, True, False):
            neon_install.install(c, state)
            cfg = json.loads((c / "config.json").read_text("utf-8"))
            self.assertEqual(cfg["other"],42)
            self.assertTrue(cfg["sidecars"]["friends"]["enabled"])
            self.assertEqual(cfg["sidecars"]["ccbridge-neon"]["enabled"],state)
        n.configure(self.folder)
        self.assertEqual(len(json.loads((self.folder/".agents/hooks.json").read_text("utf-8"))), 1)


if __name__ == "__main__":
    unittest.main()
