"""SessionDuet desktop. One same-origin window, two independent delivery backends."""
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, urlencode
import json
import os
import re
import secrets
import sqlite3
import subprocess
import sys
import threading
import time
import traceback
import webbrowser

import neon
import neon_receipts
import pair_context
import materials
from neon_install import update

HOME = Path(__file__).resolve().parent
UI = HOME / 'workbench'
PREFS = HOME / 'data' / 'workspace-ui.json'
LOCK = threading.RLock()
ERRORS = (ValueError, KeyError, OSError, sqlite3.Error)



def read_json(path):
    return json.loads(path.read_text('utf-8-sig')) if path.is_file() else {}


def readonly(path):
    return sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True, timeout=.6)


def state():
    try:
        data = read_json(neon.STATE / 'status.json')
        return bool(data.get('agentapi') and not data.get('failure') and
                    -2 <= time.time()-data['time'] < 70)
    except ERRORS:
        return False


def opus_port():
    try:
        data = read_json(neon.OPUS.with_name('status.json'))
        if data.get('state') in ['ready','online','running'] and -1 <= time.time()-data['heartbeat'] < 15:
            port = int(data['port'])
            if 0 < port < 65536 and Path(data['store']).resolve() == neon.OPUS.resolve():
                return port
    except ERRORS:
        pass
    return None


def group_id(kind,record):
    return ':'.join((kind,record[kind],record['astra']))


def historical_folders(ids):
    if not ids:
        return {}
    import catalog
    try:
        with closing(readonly(catalog.default_paths()['desktop'])) as db:
            return {sid:catalog._windows_cwd(cwd) for sid,cwd in db.execute(
                'SELECT id,cwd FROM threads WHERE id IN ('+','.join('?' for _ in ids)+')',tuple(ids))}
    except ERRORS:
        return {}


def choose_order():
    from tkinter import Tk, filedialog
    root = Tk()
    root.withdraw()
    root.attributes('-topmost',True)
    try:
        return filedialog.askopenfilename(parent=root,title='选择本组工单',
                                          filetypes=[('工单文档','*.md *.txt *.json')])
    finally:
        root.destroy()


def checked_file(name,roots):
    paths, reason = materials.locate(name,roots)
    if len(paths)!=1:
        raise ValueError('多个同名文件，请核对完整路径' if paths else reason)
    return paths[0]


def preview(path):
    if path.suffix.lower() in materials.TEXT:
        with path.open('r',encoding='utf-8-sig',errors='replace') as f:
            text=f.read(150001)
        return text[:150000]+ ('\n…文件较长，请打开项目查看全文。' if len(text)>150000 else '')
    os.startfile(str(path))


def local_folder(value):
    if not re.match(r'^[A-Za-z]:[\\/]', value):
        raise ValueError('请选择这台电脑上的项目文件夹')
    path = Path(value).resolve(strict=True)
    if not path.is_dir() or path.parent == path or str(path).startswith('\\\\'):
        raise ValueError('请选择具体的本地项目目录')
    return path


def prepare(folder):
    for rel in ('.agents', '.ccbridge',
                '.agents/hooks.json', '.agents/mcp_config.json'):
        if (folder/rel).resolve() != folder/rel:
            raise ValueError('项目配置指向了别处，已保留原文件')
    for role in ('GEMINI.md','Astra.md'):
        neon.role_text(folder,role)
    neon.configure(folder)


def choose_dir(title='选择 Neon 的项目文件夹'):
    from tkinter import Tk, filedialog
    root = Tk()
    root.withdraw()
    root.attributes('-topmost',True)
    try:
        return filedialog.askdirectory(parent=root, mustexist=True, title=title)
    finally:
        root.destroy()


def startup():
    path=Path(os.environ["LOCALAPPDATA"])/"Programs/antigravity/Antigravity.exe"
    subprocess.Popen([str(path)],cwd=path.parent,
                     env={k:v for k,v in os.environ.items() if not k.startswith("CODEX_")})


def start_opus_bridge():
    """Only launch the delivery backend. No desktop management panel."""
    import launcher
    from storage import Store
    c=launcher.configure(False,os.environ)
    c.cc=launcher.database_path(c.root,c.home,c.env)
    if (launcher.same_file(c.store,c.cc) or launcher.same_file(c.store,c.desktop)
            or launcher.same_file(c.cc,c.desktop)):
        raise ValueError('服务数据与会话目录冲突，请检查 CloudCLI 配置')
    if os.environ.get("HOME") and launcher.local_path(os.environ["HOME"])!=c.home:
        raise ValueError('当前账户的 HOME 和 USERPROFILE 不一致')
    Store(c.store)
    launcher.enable(c)
    if not opus_port():
        raise ValueError('尚未收到 Opus 桥的就绪信号，请稍后重试')


def opus_choices(replace=None):
    import catalog
    import launcher
    cfg=launcher.configure(False,os.environ)
    cc_index=launcher.database_path(cfg.root,cfg.home,cfg.env)
    used={p['astra'] for p in neon.routes().values()}
    left=set()
    if neon.OPUS.is_file():
        with closing(readonly(neon.OPUS)) as db:
            for bid,cc,native,desktop in db.execute('SELECT id,cc,native_cc,desktop FROM bindings WHERE active=1'):
                if bid==replace:
                    continue
                left.update([cc,native])
                used.add(desktop)
    return dict(opus=[s for s in catalog.list_sessions('cc',cc_index)
                      if s['id'] not in left and s['native_id'] not in left],
                astra=[s for s in catalog.list_sessions('desktop',cfg.desktop)
                       if s['native_id'] not in used])


def add_opus(left,right,replace=None):
    from storage import Store
    choices=opus_choices(replace)
    for side,selected in [('opus',left),('astra',right)]:
        if selected not in choices[side]:
            raise ValueError('所选会话已变化或绑定，请重新选择')
    return 'o:'+str(Store(neon.OPUS).bind(left,right,expected_conflicts=[],replace_id=replace))


def sessions(folder, replace=None):
    occupied = [p for p in neon.routes().values() if p != replace]
    used_neon = {p['neon'] for p in occupied}
    with closing(neon.spool(folder)) as db:
        seen = [r for r in db.execute('SELECT neon,model,stamp FROM seen ORDER BY stamp DESC')
                if r['neon'] not in used_neon]
    names = {}
    if seen:
        try:
            with closing(readonly(neon.APP/'conversation_summaries.db')) as con:
                for sid, _, _ in seen:
                    row = con.execute('SELECT title FROM conversation_summaries WHERE conversation_id=?',(sid,)).fetchone()
                    if row:
                        names[sid] = row[0]
        except ERRORS:
            pass
    left = [dict(id=cid, title=names.get(cid) or 'Antigravity 会话', model=model,
                 stamp=t, disabled='neon' not in model.lower()) for cid,model,t in seen]
    used = {pair['astra'] for pair in occupied}
    if neon.OPUS.is_file():
        with closing(readonly(neon.OPUS)) as db:
            used.update(row[0] for row in db.execute('SELECT desktop FROM bindings WHERE active=1'))
    right = [dict(id=s['id'],title=s['title'],cwd=s['cwd']) for s in neon.desktop_sessions(folder)
             if s['id'] not in used]
    return dict(neon=left, astra=right)


def neon_key(folder,slot=''):
    return 'n:' + os.path.normcase(str(folder)) + ('|' + slot if slot else '')


class Workspace:
    def __init__(self):
        self.pending = set()
        self.version = None
        self.tracking = False
        self.watch = []

    def revision(self,key):
        """A cheap check between full reads. Include SQLite WAL writes and heartbeat expiry."""
        def stamp(path):
            try:
                s=path.stat()
                return (s.st_mtime_ns,s.st_size)
            except OSError:
                return None
        return (key,state(),opus_port(),int(time.time()//(5 if self.tracking else 45)),
                *(stamp(p) for p in [PREFS,pair_context.file_for(neon.OPUS),neon.REGISTRY,neon_receipts.settings(),*self.watch]))

    def projects(self):
        pairs = neon.routes()
        prefs = read_json(PREFS)
        projects = {}
        def add_neon(folder,slot='',pair=None):
            folder = Path(folder)
            name = folder.parent.name if folder.name.lower() == 'neon' else folder.name
            key = neon_key(folder,slot)
            projects.setdefault(key,dict(key=key,kind='neon',name=name or folder.name,
                                         folder=str(folder),slot=slot,pair=pair))
        for p in pairs.values():
            add_neon(p['folder'],p.get('slot',''),p)
        for folder in prefs.get('recent', []):
            add_neon(folder)
        for slot, folder in prefs.get('extra',{}).items():
            add_neon(folder,slot)
        if neon.OPUS.is_file():
            with closing(readonly(neon.OPUS)) as db:
                db.row_factory = sqlite3.Row
                seen = set()
                for b in db.execute("""SELECT * FROM bindings WHERE active=1 OR EXISTS
                        (SELECT 1 FROM mail WHERE binding_id=bindings.id)
                        ORDER BY active DESC,id DESC"""):
                    endpoints = b['cc'],b['desktop']
                    if endpoints in seen:
                        continue
                    seen.add(endpoints)
                    key = 'o:' + str(b['id'])
                    projects[key] = dict(key=key,kind='opus',name=b['cc_title'] or b['desktop_title'],
                        archived=not b['active'],folder=b['desktop_cwd'],pair=dict(astra=b['desktop'],opus=b['cc'],active=True),
                        astraTitle=b['desktop_title'],partnerTitle=b['cc_title'],partnerFolder=b['cc_cwd'])
        for key, item in projects.items():
            item['name'] = prefs.get('labels',{}).get(key) or item['name']
        return projects

    def records(self, project):
        """Return a snapshot of the selected slot only. Never touch delivery state."""
        folder = Path(project['folder'])
        pair = project['pair']
        if project['kind']=='opus':
            with closing(readonly(neon.OPUS)) as db:
                db.row_factory = sqlite3.Row
                rows = db.execute("""SELECT m.seq,m.id,m.source,m.body,m.state,m.reply,m.detail,
                    CAST(strftime('%s',m.created) AS INTEGER) created FROM mail m
                    JOIN bindings b ON b.id=m.binding_id
                    WHERE b.cc=? AND b.desktop=? ORDER BY m.seq DESC""",
                    (pair['opus'],pair['astra']))
                items = [dict(id=r['id'],seq=r['seq'],sender='opus' if r['source']=='cc' else 'astra',
                              body=r['body'],note=r['detail'] or '',reply=r['reply'],state=r['state'],
                              created=r['created'],opus=pair['opus'],astra=pair['astra']) for r in rows]
            return dict(items=items,online=bool(opus_port()),conflict=False)
        with closing(readonly(folder/'.ccbridge/mail.sqlite3')) as db:
            db.row_factory = sqlite3.Row
            items = [dict(row) for row in neon.slot_mail(db,project['slot'])]
            model = db.execute('SELECT model FROM seen WHERE neon=?',(pair['neon'],)).fetchone() if pair else None
        conflict = ''
        if pair and (not model or 'neon' not in model[0].lower()):
            conflict = '请在 Antigravity 的原会话切回 Neon，再发一条消息。'
        if pair and neon.opus_bound(pair['astra']):
            conflict = 'Astra 同时绑定了 Opus，已暂停投递。请更换会话。'
        return dict(items=items,online=state(),model=model[0] if model else '',conflict=conflict)

    def details(self, project, resolve_files=True):
        result = self.records(project)
        pair, kind = project['pair'], project['kind']
        if resolve_files and kind=='neon':
            neon_receipts.annotate(result['items'])
            if pair:
                result['autoWake'] = neon_receipts.enabled(pair)
        prefs = read_json(PREFS).get('collections',{})
        groups = {}
        if pair:
            groups[group_id(kind,pair)] = pair
        for item in result['items']:
            gid = group_id(kind,item)
            groups.setdefault(gid,item)
            item['group'] = gid
            item['old'] = not pair or gid != group_id(kind,pair)
        # Legacy mail stores IDs only. Never borrow the replacement chat's directory.
        missing = {record['astra'] for gid,record in groups.items()
                   if kind=='neon' and record is not pair and not prefs.get(gid,{}).get('cwd')}
        history = historical_folders(missing)
        for gid, record in groups.items():
            settings = prefs.get(gid,{})
            if kind=='opus':
                other = project['partnerFolder']
            elif record is pair:
                other = pair.get('astra_cwd')
            else:
                other = settings.get('cwd') or history.get(record['astra'])
            extra = settings.get('extra',[])
            roots = materials.local_roots([project['folder'],other,*extra])
            groups[gid] = dict(id=gid,left=record[kind],right=record['astra'],
                               roots=[str(p) for p in roots],extra=extra,
                               order=settings.get('order',''),stars=settings.get('stars',[]),
                               count=0,last=0)
        for item in result['items']:
            group = groups[item['group']]
            group['last'] = max(group['last'],item['created'] or 0)
            group['count'] += 1
            if resolve_files:
                item['files'],item['missing'] = self.files(group,item)
        result['groups'] = groups
        return result

    def files(self, group, item):
        roots = [Path(v) for v in group['roots']]
        files, missing = materials.references(roots,item['body'])
        if item.get('reply'):
            replies, unresolved = materials.references(roots,item['reply'])
            files = list(dict.fromkeys(files+replies))
            missing.update(unresolved)
        return files, missing

    def collection(self, project, act, data):
        details = self.details(project,False)
        item = next((r for r in details['items'] if r['id']==data.get('id')),None)
        gid = data.get('group') or (item and item['group'])
        group = details['groups'].get(gid)
        if not group or (item and item['group']!=gid):
            raise ValueError('会话组合已变化，请刷新')
        roots = [Path(v) for v in group['roots']]
        def save(field, value):
            def edit(p):
                entry = p.setdefault('collections',{}).setdefault(gid,{})
                if entry.get(field,group[field])!=group[field]:
                    raise ValueError('设置已变化，请刷新后重试')
                entry[field] = value
            update(PREFS,edit)
        if act=='add-root':
            picked = choose_dir('为这组会话添加本地材料目录')
            if picked:
                folder = local_folder(picked)
                if folder not in roots:
                    save('extra',group['extra']+[str(folder)])
            return
        if act=='remove-root':
            save('extra',[v for v in group['extra'] if v!=data['path']])
            return
        if act=='set-order':
            if data.get('clear'):
                save('order','')
                return
            value = choose_order()
            if value:
                path = checked_file(value,roots)
                if path.suffix.lower() not in materials.TEXT:
                    raise ValueError('请选择文档')
                save('order',path.as_posix())
            return
        if act=='order':
            if not group['order']:
                raise ValueError('尚未指定工单')
            return preview(checked_file(group['order'],roots))
        if not item:
            raise ValueError('消息已移走或不属于本组')
        name = data.get('file','')
        if act=='file' or name:
            files, missing = self.files(group,item)
            path = checked_file(name,roots)
            choices = [p for info in missing.values() for p in info['paths']]
            if path.as_posix() not in files+choices:
                raise ValueError('文件已移走或不属于这条消息')
            if act=='file':
                return preview(path)
            name = path.as_posix()
        token = 'f:'+name if name else 'm:'+item['id']
        stars = set(group['stars'])
        if data['on']:
            stars.add(token)
        else:
            stars.discard(token)
        save('stars',sorted(stars))

    def handle(self, act, data):
        if act=='ping':
            return True
        if act=='rules':
            return neon.RULES.read_text('utf-8-sig')
        if act=='rules-folder':
            os.startfile(str(HOME))
            return
        if act=='opus-choices':
            return opus_choices()
        if act=='opus-bind':
            return add_opus(data['opus'],data['astra'])
        if act=='choose':
            path=choose_dir()
            if not path:
                return None
            folder=local_folder(path)
            self.pending.add(str(folder))
            return str(folder)
        if act=='open-app':
            startup()
            return
        if act=='prepare':
            if data['path'] not in self.pending:
                raise ValueError('请重新选择项目文件夹')
            folder=local_folder(data['path'])
            if str(folder)!=data['path']:
                raise ValueError('项目路径已变化')
            prepare(folder)
            def remember(prefs):
                prefs['recent']=[str(folder)]+[d for d in prefs.get('recent',[]) if d!=str(folder)]
            update(PREFS,remember)
            self.pending.discard(str(folder))
            return neon_key(folder)
        key=data.get('key')
        if act=='snapshot' and data.get('version') and data['version']==self.version:
            if self.last_revision==self.revision(key):
                return dict(unchanged=True)
        projects=self.projects()
        if act=='snapshot':
            project=projects.get(key or read_json(PREFS).get('last')) or next(iter(projects.values()),None)
            result=dict(projects=list(projects.values()),selected=project,online=state(),items=[],multiNeon=True)
            stores=[neon.OPUS]
            if project and project['kind']=='neon':
                stores.append(Path(project['folder'])/'.ccbridge/mail.sqlite3')
            self.watch=[Path(str(p)+s) for p in stores for s in ('','-wal','-journal')]
            self.last_revision=self.revision(project['key'] if project else '')
            if project:
                try:
                    result.update(self.details(project))
                except ERRORS as exc:
                    result.update(error='暂时无法读取此项目，请检查目录和消息库。'+str(exc))
            tracking=any(not r.get('old') and r.get('delivery',{}).get('status') in
                         ('queued','busy','stalled','unconfirmed') for r in result['items'])
            if tracking!=self.tracking:
                self.tracking=tracking
                self.last_revision=self.revision(project['key'] if project else '')
            self.version=None if result.get('error') else secrets.token_hex(8)
            result['version']=self.version
            return result
        if key not in projects:
            raise ValueError('项目已发生变化，请刷新')
        project=projects[key]
        folder=Path(project['folder'])
        pair=project['pair']
        if data.get('expected')!=pair:
            raise ValueError('配对已变化，请重新核对')
        if act=='remember':
            update(PREFS,lambda p:p.update(last=key))
            return
        if act in ('file','star','add-root','remove-root','order','set-order'):
            return self.collection(project,act,data)
        if project.get('archived'):
            raise ValueError('已归档的配对仅供查阅')
        if act in ('get-brief','set-brief') and pair:
            key=group_id(project['kind'],pair)
            if act=='get-brief':
                return pair_context.read(neon.OPUS,key)
            value=data['text']
            if not isinstance(value,str) or len(value)>360 or any(ord(c)<32 and c!='\n' for c in value):
                raise ValueError('请填写 360 字以内的纯文本')
            def save_brief(values):
                if values.get(key)!=data['previous']:
                    raise ValueError('本组约定已变化，请重新打开核对')
                if value.strip() or key in values:
                    values[key]=value.strip()
            update(pair_context.file_for(neon.OPUS),save_brief)
            return
        if act=='auto-wake' and project['kind']=='neon' and pair:
            neon_receipts.set_enabled(pair,data['enabled'])
            return
        if act=='label':
            label=data['label'].strip()
            if len(label)>48:
                raise ValueError('名称最多 48 个字')
            def rename(p):
                p.setdefault('labels',{})[key]=label
            update(PREFS,rename)
            return
        if act=='folder':
            if not folder.is_dir():
                raise ValueError('项目文件夹已移动')
            os.startfile(str(folder))
            return
        if act=='astra' and pair:
            os.startfile('codex://threads/'+neon.uid(pair['astra']))
            return
        if project['kind']=='opus':
            from storage import Store
            bid=int(key[2:])
            if act=='opus-replace-options':
                return opus_choices(bid)
            if act=='opus-replace':
                return add_opus(data['opus'],data['astra'],bid)
            if act=='disconnect':
                Store(neon.OPUS).unbind(bid,protect_queue=True)
                return
            if act=='settle':
                with closing(readonly(neon.OPUS)) as db:
                    row=db.execute('SELECT state FROM mail WHERE binding_id=? AND id=?',(bid,data['id'])).fetchone()
                if not row or row[0]!=data['state'] or row[0] not in ('unknown','failed'):
                    raise ValueError('这封信的状态已经改变，请重新核对。')
                Store(neon.OPUS).reconcile(data['id'],row[0],data['note'].strip())
                return
            if act=='start-opus':
                start_opus_bridge()
                return
            port=opus_port()
            if act=='opus' and port:
                webbrowser.open(f"http://127.0.0.1:{port}/session/"+quote(pair['opus'],safe=''))
                return
            raise ValueError('请先连接 Opus 桥')
        if act=='candidates':
            return sessions(folder,None if data.get('additional') else pair)
        if act=='astra-draft':
            path=local_folder(str(folder))
            draft='这是 SessionDuet 配对准备。确认当前工作目录后回复就绪，暂不发信或执行任务。配对后的首封来信会附分工。'
            os.startfile('codex://threads/new?'+urlencode(dict(path=str(path),prompt=draft)))
            return
        if pair and act in ('bind','disconnect'):
            def remember_folder(prefs):
                info = prefs.setdefault('collections',{}).setdefault(group_id('neon',pair),{})
                info['cwd'] = pair.get('astra_cwd',str(folder))
            update(PREFS,remember_folder)
        if act in ('bind','add-pair'):
            additional=act=='add-pair'
            if additional and not pair:
                raise ValueError('请先连接当前项目')
            bound=neon.bind(folder,data['neon'],data['astra'],replace=None if additional else pair,
                            slot=None if additional else project['slot'],astra_cwd=data.get('astraCwd'))
            return neon_key(folder,bound.get('slot',''))
        if act=='settle':
            if not pair:
                raise ValueError('请先选择消息所属的配对')
            with closing(neon.spool(folder)) as db,db:
                res=db.execute("""UPDATE mail SET state='closed',note='用户已核对' WHERE id=?
                        AND neon=? AND astra=?
                        AND (state='unknown' OR (state='sending' AND CAST(note AS INT) < ?))""",
                        (data['id'],pair['neon'],pair['astra'],time.time()-90))
                if res.rowcount!=1:
                    raise ValueError('消息已经变化或仍在提交中，请稍后核对')
            return
        if act=='forget' and not pair:
            def forget(prefs):
                if project['slot']:
                    prefs.get('extra',{}).pop(project['slot'],None)
                else:
                    prefs['recent']=[d for d in prefs.get('recent',[]) if Path(d)!=folder]
            update(PREFS,forget)
            return
        if not pair:
            raise ValueError('请先连接会话')
        if act=='toggle':
            def toggle(reg):
                if reg.get(pair['neon'])!=pair:
                    raise ValueError('配对已变化，请刷新')
                reg[pair['neon']]['active']=not pair['active']
            update(neon.REGISTRY,toggle)
            return
        if act=='disconnect':
            def keep_history(prefs):
                if project['slot']:
                    prefs.setdefault('extra',{})[project['slot']]=str(folder)
                else:
                    prefs['recent']=list(dict.fromkeys([str(folder)]+prefs.get('recent',[])))
            update(PREFS,keep_history)
            neon.disconnect(folder,pair)
            return
        raise ValueError('无此操作')

class Server(ThreadingHTTPServer):
    daemon_threads=True
    allow_reuse_address=False
    def __init__(self, workspace):
        super().__init__(('127.0.0.1',0),Handler)
        self.ui=workspace
        self.host='127.0.0.1:'+str(self.server_port)
        self.secret=secrets.token_urlsafe(32)
        self.url='http://'+self.host+'/#'+self.secret
        self.last=time.monotonic()
        self.closing=False


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def body(self, code, mime, content):
        self.send_response(code)
        self.send_header('Content-Type',mime+'; charset=utf-8')
        self.send_header('Content-Length',str(len(content)))
        self.send_header('Content-Security-Policy',"default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'none'")
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        files={'/':('index.html','text/html'),'/app.js':('app.js','text/javascript'),'/style.css':('style.css','text/css'),'/logo.svg':('logo.svg','image/svg+xml')}
        if self.headers.get('Host')!=self.server.host or self.path not in files:
            return self.send_error(404)
        name,mime=files[self.path]
        self.body(200,mime,(UI/name).read_bytes())

    def do_POST(self):
        if (self.path!='/api' or self.headers.get('Host')!=self.server.host or
            self.headers.get('Origin')!='http://'+self.server.host or
            not secrets.compare_digest(self.headers.get('Authorization','').encode(),self.server.secret.encode())):
            return self.send_error(403)
        try:
            size=int(self.headers.get('Content-Length',0))
            if not 0<size<=65536:
                raise ValueError('请求过长')
            data=json.loads(self.rfile.read(size))
            self.server.last=time.monotonic()
            self.server.closing=data.get('act')=='window-closed'
            if self.server.closing:
                return self.body(204,'application/json',b'')
            with LOCK:
                result=self.server.ui.handle(data['act'],data)
            payload=dict(ok=True,result=result)
        except Exception as exc:
            payload=dict(ok=False,error=str(exc) or '操作未完成')
        self.body(200,'application/json',json.dumps(payload,ensure_ascii=False).encode())


def serve_window(server):
    server.timeout=2
    try:
        while time.monotonic()-server.last<(8 if server.closing else 180):
            server.handle_request()
    finally:
        server.server_close()


def launch():
    server=Server(Workspace())
    paths=[Path(os.environ.get(loc,''))/name for loc in ('ProgramFiles','ProgramFiles(x86)','LOCALAPPDATA')
           for name in ('Google/Chrome/Application/chrome.exe','Microsoft/Edge/Application/msedge.exe')]
    browser=next((p for p in paths if p.is_file()),None)
    if browser:
        profile=HOME/'data'/'ui-browser'
        env={k:v for k,v in os.environ.items() if not k.startswith('CODEX_')}
        subprocess.Popen([browser,'--user-data-dir='+str(profile),'--no-first-run','--no-default-browser-check',
                          '--disable-sync','--disable-background-networking','--window-size=1170,840',
                          '--app='+server.url],env=env)
    elif not webbrowser.open(server.url):
        raise OSError('未找到默认浏览器')
    serve_window(server)


if __name__=='__main__':
    try:
        launch()
    except Exception:
        (HOME/'data').mkdir(exist_ok=True)
        (HOME/'data'/'workbench-error.log').write_text(traceback.format_exc(),encoding='utf8')
        from tkinter import messagebox
        messagebox.showerror('SessionDuet','协作台启动失败，请检查 daily/data/workbench-error.log。')
