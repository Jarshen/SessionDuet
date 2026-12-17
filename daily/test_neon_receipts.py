"""Isolated Desktop queue, thread history and URL opener. No model calls."""
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

import neon as n
import neon_receipts as rc


def uid():
    return str(uuid4())


class Receipts(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.multiple(n, STATE=root, DESKTOP=root, REGISTRY=root/'routes.json',
                                         OPUS=root/'opus.sqlite3'))
        self.open = self.enterContext(patch.object(rc.os,'startfile'))
        self.now = 1797349796
        self.clock = self.enterContext(patch.object(rc.time,'time',return_value=self.now))
        self.pair = dict(neon=uid(),astra=uid(),folder=str(root),active=True)
        self.thread = self.pair['astra']
        self.routes()
        self.mail = self.enterContext(closing(n.spool(root,True)))
        with self.mail:
            self.mail.execute("INSERT INTO seen VALUES(?,'Neon',0)",(self.pair['neon'],))
        def create(name,sql):
            conn=self.enterContext(closing(sqlite3.connect(root/name,isolation_level=None)))
            conn.executescript(sql)
            return conn
        self.queue=create('queue_1.sqlite','CREATE TABLE queued_items(id,thread_id,payload_json,queue_order,created_at_ms)')
        self.history=create('thread_history_1.sqlite',"""
            CREATE TABLE thread_turns(thread_id,status,completed_at,rollout_ordinal);
            CREATE TABLE thread_items(thread_id,turn_id,item_type,item_json,created_at_ms,rollout_ordinal);""")
        self.state=create('state_5.sqlite','CREATE TABLE threads(id,archived)')
        self.state.execute('INSERT INTO threads VALUES(?,0)',(self.thread,))
        self.history.execute("INSERT INTO thread_turns VALUES(?,'completed',?,1)",(self.thread,self.now-13360))
        self.mid=self.send()
        self.clock.return_value+=31

    def routes(self):
        n.REGISTRY.write_text(json.dumps({self.pair['neon']:self.pair}),'utf8')

    def send(self):
        mid = n.enqueue(Path(self.pair['folder']),'neon',self.pair['neon'],uid(),'请看 P2')['id']
        def submit(pair,row):
            self.text=n.envelope(row)
            payload=json.dumps(dict(UserInput=dict(content=[dict(type='text',text=self.text)])))
            self.queue.execute('INSERT INTO queued_items VALUES(?,?,?,0,?)',
                               (uid(),pair['astra'],payload,int(rc.time.time()*1000)))
            return 'submitted','Desktop 已入队'
        n.dispatch(self.mail,self.pair,submit)
        return mid

    def received(self, text, thread=None):
        payload=json.dumps(dict(type='userMessage',content=[dict(type='text',text=text)]))
        self.history.execute("INSERT INTO thread_items VALUES(?,'turn','userMessage',?,?,2)",
                             (thread or self.thread,payload,int(rc.time.time()*1000)))

    def info(self):
        item=dict(self.mail.execute("SELECT * FROM mail WHERE id=?",(self.mid,)).fetchone())
        rc.annotate([item])
        return item['delivery']

    def test_delayed_then_received_no_resend(self):
        self.clock.return_value=self.now+29
        self.assertEqual(self.info()['status'],'queued')
        self.assertFalse(rc.poll())
        self.open.assert_not_called()
        self.clock.return_value+=3
        self.assertEqual(self.info()['status'],'stalled')
        self.assertFalse(rc.poll())
        self.clock.return_value+=110
        self.assertFalse(rc.poll())
        self.open.assert_called_once_with('codex://threads/'+self.thread)
        self.assertEqual(self.info()['wake']['result'],'requested')
        self.assertEqual(self.queue.execute('SELECT count(*) FROM queued_items').fetchone()[0],1)
        self.queue.execute('DELETE FROM queued_items')
        self.assertEqual(self.info()['status'],'unconfirmed')
        self.received('转述 '+self.text)
        self.received(self.text,uid())
        self.received(self.text+'改动')
        self.assertEqual(self.info()['status'],'unconfirmed')
        self.received('【CCBridge · 当前协作分工】\n分工\n\n'+self.text.replace('SessionDuet','CCBridge')+'\n')
        self.assertEqual(self.info()['turn'],'turn')
        self.assertEqual(self.info()['status'],'received')

    def test_busy_interrupted_archived_no_wake(self):
        for status in ['inProgress','interrupted','failed','unknown']:
            self.history.execute('UPDATE thread_turns SET status=?',(status,))
            if status=='inProgress':
                self.assertEqual(self.info()['status'],'busy')
            self.assertFalse(rc.poll())
        self.history.execute("UPDATE thread_turns SET status='completed'")
        self.state.execute("UPDATE threads SET archived=1")
        self.assertFalse(rc.poll())
        self.open.assert_not_called()

    def test_pause_switch_rebind_and_conflict(self):
        rc.set_enabled(self.pair,False)
        rc.poll()
        rc.set_enabled(self.pair,True)
        self.pair['active']=False
        self.routes()
        rc.poll()
        self.pair['active']=True
        rc.try_wake(self.pair)
        self.routes()
        with patch.object(n,'opus_bound',return_value=True):
            rc.poll()
        self.pair['neon']=uid()
        self.routes()
        rc.poll()
        self.open.assert_not_called()

    def test_unrelated_queue_and_expiry(self):
        self.queue.execute("INSERT INTO queued_items VALUES(?,?,?,1,?)",(uid(),self.thread,'{}',self.now*1000))
        rc.poll()
        self.queue.execute("DELETE FROM queued_items WHERE queue_order=1")
        self.clock.return_value+=rc.MAX_AGE
        rc.poll()
        self.open.assert_not_called()

    def test_multiple_letters_concurrent_open_once(self):
        self.send()
        with ThreadPoolExecutor(max_workers=3) as workers:
            self.assertEqual(list(workers.map(lambda _:rc.poll(),range(3))),[[],[],[]])
        self.open.assert_called_once()
        self.assertEqual(len(rc.attempts(self.thread)),2)
        self.assertEqual(self.queue.execute('SELECT count(*) FROM queued_items').fetchone()[0],2)

    def test_already_in_history_suppresses_wake(self):
        self.received(self.text)
        self.assertTrue(self.info()['duplicate'])
        rc.poll()
        self.open.assert_not_called()

    def test_open_failed_and_restart(self):
        self.open.side_effect=OSError('not registered')
        rc.poll()
        self.clock.return_value+=120
        rc.poll()
        self.assertEqual(self.info()['wake']['result'],'failed')
        self.open.assert_called_once()

    def test_missing_history_and_second_check(self):
        original=rc.eligible
        def drain(pair,now):
            result=original(pair,now)
            self.queue.execute('DELETE FROM queued_items')
            return result
        with patch.object(rc,'eligible',side_effect=drain):
            rc.poll()
        self.send()
        self.clock.return_value+=42
        self.history.execute("DROP TABLE thread_items")
        self.assertTrue(rc.poll())
        self.open.assert_not_called()

    def test_transition_stops_when_sidecar_changes(self):
        status = n.STATE/'status.json'
        def heartbeat(pid):
            status.write_text(json.dumps(dict(pid=pid,time=self.clock.return_value,agentapi='test')))
        heartbeat(1)
        with patch.object(rc.time,'sleep',side_effect=lambda _:heartbeat(2)) as sleep:
            rc.follow_legacy(1)
        sleep.assert_called_once()
        self.open.assert_called_once()

    def test_global_cooldown_and_new_mail(self):
        rc.poll()
        self.queue.execute('DELETE FROM queued_items')
        self.send()
        self.clock.return_value+=rc.WAIT+1
        rc.poll()
        self.open.assert_called_once()
        self.clock.return_value+=rc.COOLDOWN
        rc.poll()
        self.assertEqual(self.open.call_count,2)

    def test_hook_delivery_is_not_native(self):
        row=dict(sender='neon',state='submitted',note='Astra 回合内取件 · a')
        rc.annotate([row])
        self.assertEqual(row['delivery']['status'],'taken')


if __name__=='__main__':
    unittest.main()
