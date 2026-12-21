"""Verify deployment orchestration with temporary synthetic data only."""
import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import check

class Deployment(unittest.TestCase):
    def setUp(self):
        context=contextlib.ExitStack()
        self.addCleanup(context.close)
        root=Path(context.enter_context(tempfile.TemporaryDirectory()))
        self.target=root/check.FRONT
        self.target.write_bytes(b'baseline')
        self.out=root/'local'
        self.out.mkdir()
        self.logs=root/'logs'
        self.logs.mkdir()
        self.log=self.logs/'gameprocess_log.txt'
        self.log.write_bytes(b'[2026-01-01 01:00:00] AppID 213120 adding PID 22 as a tracked process\n')
        context.enter_context(patch.dict(os.environ,FOC_STEAM_LOGS=str(self.logs)))
        context.enter_context(patch.multiple(check,BASE=root,OUT=self.out,
            BACKUP=self.out/'original',STAGED=self.out/'test',
            RELEASE=check.digest(b'baseline'),stage=self.stage))
        self.process=context.enter_context(patch.object(check.subprocess,'run'))
        self.process.return_value.stdout=b'0'
        self.process.return_value.stderr=b''
        self.clock=0
        self.tick=lambda:None
        context.enter_context(patch.object(check.time,'monotonic',lambda:self.clock))
        context.enter_context(patch.object(check.time,'sleep',self.sleep))
        context.enter_context(contextlib.redirect_stdout(io.StringIO()))
        context.enter_context(contextlib.redirect_stderr(io.StringIO()))

    def stage(self,target):
        check.STAGED.write_bytes(b'development')
        return {'sha256':check.digest(b'development')}

    def sleep(self,delay):
        self.clock+=delay
        self.tick()

    def finish(self):
        with self.log.open('ab') as f:
            f.write(b'[2026-01-01 01:00:04] AppID 213120 no longer tracking PID 22, exit code 0\n')

    def invoke(self,action='install',wait=5,code=0):
        with patch.object(check.sys,'argv',['check.py',action,'--wait',str(wait)]):
            self.assertEqual(check.main(),code)
        return json.loads((self.out/'checks.jsonl').read_text('utf8').splitlines()[-1])

    def test_wait_then_apply_once_and_restore(self):
        self.tick=self.finish
        self.assertTrue(self.invoke()['waited'])
        self.assertEqual(self.target.read_bytes(),b'development')
        self.assertEqual(self.invoke()['status'],'already_installed')
        self.invoke('restore')
        self.assertEqual(self.target.read_bytes(),b'baseline')

    def test_timeout(self):
        self.assertEqual(self.invoke(code=1)['error'],'TimeoutError')
        self.assertEqual(self.clock,5)
        self.assertEqual(self.target.read_bytes(),b'baseline')

    def test_immediate_refusal(self):
        self.assertEqual(self.invoke(wait=0,code=1)['error'],'GameRunning')
        self.assertEqual(self.clock,0)

    def test_cancel(self):
        def cancel():raise KeyboardInterrupt
        self.tick=cancel
        self.assertEqual(self.invoke(code=130)['status'],'cancelled')
        self.assertEqual(self.target.read_bytes(),b'baseline')

    def test_parallel_invocation(self):
        import msvcrt
        with (self.out/'deployment.lock').open('a+b') as f:
            msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            self.assertEqual(self.invoke(code=1)['error'],'RuntimeError')
        self.assertEqual(self.target.read_bytes(),b'baseline')

    def test_change_during_wait(self):
        def change():
            self.finish()
            self.target.write_bytes(b'other mod')
        self.tick=change
        self.assertEqual(self.invoke(code=1)['error'],'ValueError')
        self.assertEqual(self.target.read_bytes(),b'other mod')

    def test_process_restarted(self):
        self.finish()
        from subprocess import CompletedProcess
        self.process.side_effect=[CompletedProcess([],0,b'0',b''),CompletedProcess([],0,b'1',b'')]
        self.assertEqual(self.invoke(code=1)['error'],'GameRunning')
        self.assertEqual(self.target.read_bytes(),b'baseline')

    def test_access_denied(self):
        self.finish()
        with patch.object(check.os,'replace',side_effect=PermissionError()):
            self.assertEqual(self.invoke(code=1)['error'],'PermissionError')
        self.assertEqual(self.target.read_bytes(),b'baseline')

if __name__=='__main__':unittest.main()
