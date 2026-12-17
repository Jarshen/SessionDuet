"""Read Desktop receipts without editing its queue or starting a second model client."""
from contextlib import closing
import json
import os
from pathlib import Path
import re
import sqlite3
import time

import neon
from neon_install import update

WAIT = 30
MAX_AGE = 15 * 60
COOLDOWN = 90
ERRORS = (OSError, sqlite3.Error, ValueError, KeyError, TypeError, AttributeError)
HEADER = re.compile(r'(?m)^【(SessionDuet|CCBridge) · Neon 来信 ([a-f0-9-]{36})】')


def readonly(path):
    return closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True,timeout=.2))


def settings():
    return neon.STATE / 'wake-settings.json'


def enabled(pair):
    path = settings()
    if not path.exists():
        return True
    prefs = json.loads(path.read_text('utf-8'))
    return prefs.get(pair['neon']+':'+pair['astra'],True) is True


def set_enabled(pair, value):
    if type(value) is not bool:
        raise ValueError('唤醒选项无效')
    def change(prefs):
        prefs[pair['neon']+':'+pair['astra']] = value
    update(settings(),change)


def native(row):
    return (row['sender']=='neon' and row['state']=='submitted'
            and row['note'].startswith('Desktop 已入队'))


def identify(payload, letters, queued):
    """Match the exact generated input, never a UUID quoted in a diagnostic."""
    item = json.loads(payload)
    if queued:
        item = item.get('UserInput',{})
    elif item.get('type')!='userMessage':
        return None
    content = item.get('content',[])
    if len(content)!=1 or content[0].get('type')!='text':
        return None
    text = content[0]['text']
    match = HEADER.search(text)
    if not match:
        return None
    brand, mid = match.groups()
    if match.start() and not text.startswith('【'+brand+' · 当前协作分工】\n'):
        return None
    if mid not in letters:
        return None
    expected = neon.envelope(letters[mid]).replace('【SessionDuet · ', '【'+brand+' · ',1)
    # Desktop may append a final line break when starting a queued turn.
    return mid if text[match.start():].rstrip('\r\n')==expected.rstrip('\r\n') else None


def queue(thread):
    with readonly(neon.DESKTOP/'queue_1.sqlite') as db:
        return db.execute("""SELECT id,created_at_ms,payload_json FROM queued_items
            WHERE thread_id=? ORDER BY queue_order""",(thread,)).fetchall()


def history(thread, letters):
    received = {}
    with readonly(neon.DESKTOP/'thread_history_1.sqlite') as db:
        latest = db.execute("""SELECT status,completed_at FROM thread_turns
            WHERE thread_id=? ORDER BY rollout_ordinal DESC LIMIT 1""",(thread,)).fetchone()
        since = min(row['created'] for row in letters.values())*1000
        for stamp,turn,payload in db.execute("""SELECT created_at_ms,turn_id,item_json FROM thread_items
                WHERE thread_id=? AND item_type='userMessage' AND created_at_ms>=?
                ORDER BY rollout_ordinal""",(thread,since)):
            mid = identify(payload,letters,False)
            if mid and stamp>=letters[mid]['created']*1000:
                received.setdefault(mid,dict(status='received',at=stamp//1000,turn=turn))
    return latest,received


def attempts_path():
    return neon.STATE/'wake.sqlite3'


def attempts(thread):
    if not attempts_path().exists():
        return {}
    with readonly(attempts_path()) as db:
        return {mid:dict(at=at,result=result) for mid,at,result in db.execute(
            "SELECT mail,at,result FROM wakes WHERE thread=?",(thread,))}


def annotate(items):
    """Presentation only. A missing queue row is never a receipt."""
    groups = {}
    for row in items:
        if row.get('state')!='submitted':
            continue
        if native(row):
            groups.setdefault(row['astra'],{})[row['id']] = row
        elif (row['sender']=='neon' and row['state']=='submitted'
              and row['note'].startswith('Astra 回合内取件')):
            row['delivery'] = dict(status='taken')
    for thread, letters in groups.items():
        pending, received, log, latest = {}, {}, {}, None
        try:
            for _,stamp,payload in queue(thread):
                mid = identify(payload,letters,True)
                if mid and stamp>=letters[mid]['created']*1000:
                    pending[mid] = stamp//1000
        except ERRORS:
            pass
        try:
            latest, received = history(thread,letters)
        except ERRORS:
            pass
        try:
            log = attempts(thread)
        except ERRORS:
            pass
        for mid,row in letters.items():
            if mid in received:
                info = received[mid]
                if mid in pending:
                    info['duplicate'] = True
            elif mid in pending:
                at = pending[mid]
                status = 'queued'
                if latest and latest[0]=='inProgress':
                    status = 'busy'
                elif time.time()-at>=WAIT:
                    status = 'stalled'
                info = dict(status=status,at=at)
            else:
                info = dict(status='unconfirmed')
            if mid in log:
                info['wake'] = log[mid]
            row['delivery'] = info


def eligible(pair, now):
    """Only an idle, current pair whose entire queue consists of its own verified mail."""
    thread = neon.uid(pair['astra'])
    entries = queue(thread)
    if not entries or not enabled(pair) or not pair['active']:
        return ()
    age = now-entries[0][1]/1000
    if not WAIT<=age<=MAX_AGE or neon.opus_bound(thread):
        return ()
    if neon.routes().get(pair['neon'])!=pair:
        return ()
    with readonly(neon.DESKTOP/'state_5.sqlite') as db:
        if not db.execute("SELECT 1 FROM threads WHERE id=? AND archived=0",(thread,)).fetchone():
            return ()
    path = Path(pair['folder'])/'.ccbridge/mail.sqlite3'
    if path.resolve()!=path:
        return ()
    with readonly(path) as db:
        db.row_factory = sqlite3.Row
        model = db.execute("SELECT model FROM seen WHERE neon=?",(pair['neon'],)).fetchone()
        if not model or 'neon' not in (model[0] or '').lower():
            return ()
        letters = {r['id']:r for r in db.execute("""SELECT * FROM mail
            WHERE neon=? AND astra=? AND sender='neon' AND state='submitted'""",
            (pair['neon'],thread)) if native(r)}
    batch = {}
    for _,stamp,payload in entries:
        mid = identify(payload,letters,True)
        if not mid or mid in batch or not letters[mid]['created']<=stamp/1000<=now:
            return ()
        batch[mid] = letters[mid]
    latest, received = history(thread,batch)
    if (received or not latest or latest[0]!='completed' or not latest[1]
            or now-latest[1]<WAIT):
        return ()
    return tuple(batch)


def try_wake(pair):
    """Claim once before opening. Never queue, resend, resume in CLI, or change a turn."""
    now = int(time.time())
    mids = eligible(pair,now)
    if not mids:
        return
    with closing(sqlite3.connect(attempts_path(),timeout=.25)) as db:
        with db:
            db.execute("""CREATE TABLE IF NOT EXISTS wakes(
                mail TEXT PRIMARY KEY,thread TEXT NOT NULL,at INTEGER NOT NULL,result TEXT NOT NULL)""")
            db.execute('BEGIN IMMEDIATE')
            if db.execute('SELECT 1 FROM wakes WHERE at>? LIMIT 1',(now-COOLDOWN,)).fetchone():
                return
            if any(db.execute('SELECT 1 FROM wakes WHERE mail=?',(mid,)).fetchone() for mid in mids):
                return
            if eligible(pair,time.time())!=mids:
                return
            db.executemany("INSERT INTO wakes VALUES(?,?,?,'requested')",
                           [(mid,pair['astra'],now) for mid in mids])
        try:
            os.startfile('codex://threads/'+neon.uid(pair['astra']))
        except OSError:
            with db:
                db.executemany("UPDATE wakes SET result='failed' WHERE mail=?",[(mid,) for mid in mids])


def poll():
    failures = []
    for pair in neon.routes().values():
        if not pair.get('active'):
            continue
        try:
            try_wake(pair)
        except ERRORS as exc:
            failures.append(type(exc).__name__)
    return failures


def follow_legacy(pid):
    """Cover an already running sidecar until its next normal restart. Never deliver mail."""
    path = neon.STATE/'status.json'
    heartbeat = neon.STATE/'wake-transition.json'
    while True:
        status = json.loads(path.read_text('utf-8'))
        if (status.get('pid')!=pid or 'wake_after_seconds' in status
                or not status.get('agentapi') or not -2<=time.time()-status['time']<65):
            return
        try:
            errors = poll()
        except ERRORS as exc:
            errors = [type(exc).__name__]
        update(heartbeat,lambda data:data.update(pid=os.getpid(),sidecar=pid,time=time.time(),
                                                wake_after_seconds=WAIT,wake_errors=errors))
        time.sleep(6)


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--follow-sidecar-pid',type=int,required=True)
    follow_legacy(parser.parse_args().follow_sidecar_pid)
