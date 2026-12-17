"""Isolated desktop integration fixture. Never uses production delivery or launch handlers."""
from pathlib import Path
from contextlib import closing
import os,sys,tempfile,json,time,sqlite3,threading,uuid
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import workspace as w
import neon

def seed(folder):
    stamp=int(time.time())
    for n in range(2):
        cid=str(uuid.UUID(int=n+1))
        neon.register(folder,dict(conversationId=cid, workspacePaths=[str(folder)],
            transcriptPath=str(neon.APP/'brain'/cid/'.system_generated/logs/transcript.jsonl'),
            modelName='gemini-4-neon-high',hookEventName='PreInvocation'))
    with closing(neon.spool(folder)) as db,db:
        db.execute('update seen set stamp=?',(stamp,))


def run():
    with tempfile.TemporaryDirectory() as td:
        tmp=Path(td).resolve()
        folder=tmp/'分析平台'/'modules'/'示例 项目'
        folder.mkdir(parents=True)
        other=tmp/'另一项目'
        other.mkdir()
        neon.STATE=tmp/'neon'
        neon.STATE.mkdir()
        neon.DESKTOP=tmp
        neon.REGISTRY=neon.STATE/'routes.json'
        neon.APP=tmp/'app'
        neon.OPUS=tmp/'bridge.sqlite3'
        w.PREFS=tmp/'prefs.json'
        demo=[dict(id=str(uuid.UUID(int=10+i)),title='演示会话 '+str(i),cwd=str(folder)) for i in range(2)]
        demo.extend([dict(id=str(uuid.UUID(int=12)),title='研究 Pipeline 数据吞吐量',cwd=str(folder.parent.parent)),
                     dict(id=str(uuid.UUID(int=13)),title='演示会话 0',cwd=str(other))])
        neon.desktop_sessions=lambda f:demo
        extras=tmp/'参考资料'
        extras.mkdir()
        (extras/'demo.md').write_text('另一个版本',encoding='utf8')
        w.choose_dir=lambda *args:str(extras if args else folder)
        w.choose_order=lambda:str(folder/'notes'/'demo.md')
        ops=[]
        w.startup=lambda:ops.append('neon')
        w.start_opus_bridge=lambda:ops.append('bridge-only')
        w.opus_port=lambda:3001 if 'bridge-only' in ops else None
        w.os.startfile=lambda p:ops.append(p)
        w.webbrowser.open=lambda url:ops.append(url)
        w.state=lambda:True
        def choose_opus(replace=None):
            def endpoint(name,idx):
                sid=str(uuid.UUID(int=idx))
                return [dict(id=sid,native_id=sid,title=name,cwd=str(folder))]
            result=dict(opus=endpoint('测试 Opus',100),astra=endpoint('测试 Astra',101))
            result['astra'].append(dict(endpoint('跨目录 Astra',104)[0],cwd=str(other)))
            if replace:
                result['opus']+=endpoint('另一条 Opus',102)
                result['astra']+=endpoint('另一条 Astra',103)
            return result
        w.opus_choices=choose_opus
        class Fixture(w.Workspace):
            def handle(self,act,data):
                if act=='project-files':
                    return sorted(child.name for child in folder.iterdir())
                if act=='remote-files':
                    return sorted(child.name for child in other.iterdir())
                if act=='seed':
                    seed(folder)
                    return
                if act=='ops':return ops
                if act=='opus-issue':
                    with closing(sqlite3.connect(neon.OPUS)) as db,db:
                        db.execute("""INSERT INTO mail(id,binding_id,source,body,state)
                            SELECT ?,id,'cc','核对 Opus 投递','unknown' FROM bindings WHERE active=1""",(str(uuid.uuid4()),))
                    return
                if act=='messages':
                    (folder/'demo.md').write_text('本地版本',encoding='utf8')
                    (folder/'notes').mkdir()
                    (folder/'notes/demo.md').write_text('本机文档 <script>unsafe</script>', encoding='utf8')
                    (folder/'notes/original.md').write_text('早先材料',encoding='utf8')
                    with closing(neon.spool(folder)) as db,db:
                        for i in range(207):
                            body='记录 '+str(i)
                            if i==206:body='内容 <script>alert(1)</script> 参见 notes/demo.md。'+'长段文字测试。'*80+'关键词末尾'
                            if i==205:body='外部资料 demo.md 和 missing.md'
                            if i==204:body='复核 original.md'
                            if i==203:body='原件 notes/original.md'
                            pair=next(iter(neon.routes().values()))
                            db.execute('INSERT INTO mail(id,neon,astra,sender,body,state,created) VALUES (?,?,?,?,?,?,?)',
                                (str(uuid.uuid4()),pair['neon'],pair['astra'],'astra' if i%2 else 'neon',body,'unknown' if i==0 else 'submitted',int(time.time())))
                    return
                if act=='incoming':
                    pair=next(iter(neon.routes().values()))
                    neon.enqueue(folder,'neon',pair['neon'],str(uuid.uuid4()),'新到消息')
                    return
                if act=='delivered':
                    with closing(neon.spool(folder)) as db:
                        pair=next(iter(neon.routes().values()))
                        row=neon.head(db,pair)
                        neon.dispatch(db,pair,lambda *_:('submitted','Desktop 已入队'))
                    stamp=(int(time.time())-65)*1000
                    with closing(neon.spool(folder)) as db,db:
                        db.execute("UPDATE mail SET created=? WHERE id=?",(stamp//1000,row['id']))
                    payload=json.dumps(dict(UserInput=dict(content=[dict(type='text',text=neon.envelope(row))])))
                    with closing(sqlite3.connect(tmp/'queue_1.sqlite')) as db,db:
                        db.execute('CREATE TABLE queued_items(id,thread_id,created_at_ms,payload_json,queue_order)')
                        db.execute('INSERT INTO queued_items VALUES (1,?,?,?,0)',(pair['astra'],stamp,payload))
                    with closing(sqlite3.connect(tmp/'thread_history_1.sqlite')) as db,db:
                        db.execute('CREATE TABLE thread_turns(thread_id,status,completed_at,rollout_ordinal)')
                        db.execute('CREATE TABLE thread_items(thread_id,created_at_ms,turn_id,item_json,item_type,rollout_ordinal)')
                    return
                if act=='consumed':
                    with closing(sqlite3.connect(tmp/'queue_1.sqlite')) as db,db:
                        target,payload=db.execute('SELECT thread_id,payload_json FROM queued_items').fetchone()
                        db.execute('DELETE FROM queued_items')
                    data=json.loads(payload)['UserInput']
                    with closing(sqlite3.connect(tmp/'thread_history_1.sqlite')) as db,db:
                        db.execute("INSERT INTO thread_items VALUES(?,?,'test-turn',?,'userMessage',1)",
                                   (target,int(time.time()*1000),json.dumps(dict(type='userMessage',**data))))
                    return
                return super().handle(act,data)
        server=w.Server(Fixture())
        print(server.url,flush=True)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        sys.stdin.readline()
        server.shutdown()
        server.server_close()

if __name__=='__main__':
    if '--window-test' in sys.argv:
        class WindowTest(w.Workspace):
            def handle(self,act,data):
                if act=='snapshot':
                    return dict(projects=[],selected=None,online=False,items=[])
                raise ValueError('窗口回收测试')
        server=w.Server(WindowTest())
        print(server.url,flush=True)
        w.serve_window(server)
    elif '--readonly' in sys.argv:
        class Preview(w.Workspace):
            def handle(self,act,data):
                if act=='remember':return
                if act not in ('snapshot','candidates'):
                    raise ValueError('只读验收')
                return super().handle(act,data)
        server=w.Server(Preview())
        print(server.url,flush=True)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        sys.stdin.readline()
        server.shutdown()
        server.server_close()
    else:
        run()
