"""Read-only attachment resolution and per-pair preferences in a temporary workspace."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import materials as m
import workspace as w


class Materials(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.left = self.base/'Neon'
        self.right = self.base/'Astra 项目'
        self.extra = self.base/'参考'
        for folder in (self.left,self.right,self.extra):
            folder.mkdir()
        self.roots = [self.left,self.right]
        self.sample = self.right/'样片'/'A01.jpg'
        self.sample.parent.mkdir()
        self.sample.touch()
        self.doc = self.right/'测试 文档.md'
        self.doc.write_text('hello',encoding='utf8')

    def test_relative_absolute_and_quoted(self):
        for value in [str(self.sample),'样片/A01.jpg','"'+str(self.sample)+'"',
                      'A01.jpg，目录为 '+self.sample.parent.as_posix()+'/ 。']:
            self.assertEqual(m.references(self.roots,value),([self.sample.as_posix()],{}))
        for value in [str(self.doc),'"测试 文档.md"']:
            self.assertEqual(m.references(self.roots,value)[0],[self.doc.as_posix()])

    def test_parent_only_inside_permitted_roots(self):
        value='../Astra 项目/样片/A01.jpg'
        self.assertEqual(m.locate(value,[self.left])[0],[])
        self.assertEqual(m.locate(value,self.roots)[0],[self.sample])
        for name in ['../secret.md','//server/share/a.md','C:secret.md','file.exe',
                     'file.txt:other.md','.codex/secret.json','../参考/report.md']:
            self.assertFalse(m.locate(name,self.roots)[0])
        self.assertFalse(m.references(self.roots,'https://web/样片/A01.jpg')[0])

    def test_alias_target_outside(self):
        name = self.left/'test.md'
        name.touch()
        with patch.object(Path,'resolve',return_value=self.doc):
            self.assertFalse(m.locate(name,[self.left])[0])

    def test_ambiguity_and_missing(self):
        for folder in self.roots:
            (folder/'same.md').touch()
        files,missing = m.references(self.roots,'same.md、lost.jpg')
        self.assertFalse(files)
        self.assertEqual(len(missing['same.md']['paths']),2)
        self.assertIn('未找到',missing['lost.jpg']['reason'])
        self.assertEqual(m.references(self.roots,str(self.left/'same.md'))[0],[(self.left/'same.md').as_posix()])

    def test_old_session_and_settings(self):
        pair = dict(neon='n1',astra='a1',astra_cwd=str(self.right))
        project = dict(pair=pair,kind='neon',folder=str(self.left))
        app = w.Workspace()
        def records(p):
            return dict(items=[dict(id=key,neon=key,astra=a,body='参考.md',created=10)
                               for key,a in [('n1','a1'),('n2','a2')]])
        settings = self.base/'prefs.json'
        file = self.extra/'参考.md'
        file.write_text('本组资料',encoding='utf8')
        request = dict(group='neon:n1:a1',id='n1')
        def call(act,**data):
            return app.collection(project,act,request|data)
        with patch.object(w,'PREFS',settings),patch.object(w,'historical_folders',return_value={}), \
                patch.object(app,'records',records),patch.object(w,'choose_dir',return_value=str(self.extra)):
            call('add-root')
            call('star',on=True)
            call('star',on=True,file=str(file))
            with patch.object(w,'choose_order',return_value=str(file)):
                call('set-order')
            self.assertEqual(call('order'),'本组资料')
            self.assertEqual(call('file',file=str(file)),'本组资料')
            group = app.details(project)['groups']['neon:n2:a2']
            self.assertEqual(group['roots'],[str(self.left)])
            self.assertFalse(group['order'] or group['stars'])
            for opts in [dict(id='n2'),dict(id='n2',group=group['id']),dict(file=str(self.doc))]:
                with self.assertRaises(ValueError):
                    call('file',**(dict(file=str(file))|opts))
            call('remove-root',path=str(self.extra))
            for act in ('order','file'):
                with self.assertRaises(ValueError):
                    call(act,file=str(file))


if __name__=='__main__':
    unittest.main()
