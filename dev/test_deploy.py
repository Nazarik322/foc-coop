"""Integration tests in an isolated tree with only menu files and test logs."""
import json, os, shutil, subprocess, sys, tempfile, time
from pathlib import Path
from foc_panel import BASE, FRONT, digest
from diagnose import RELEASE

if not __debug__:raise RuntimeError('Assertions required')
here=Path(__file__).resolve().parent
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    work=root/'dev'
    work.mkdir()
    for path in here.glob('*.py'):shutil.copyfile(path,work/path.name)
    cooked=root/'steam/steamapps/common/test/TransGame/CookedPC'
    cooked.mkdir(parents=True)
    logs=root/'steam/logs'
    logs.mkdir()
    log=logs/'gameprocess_log.txt'
    game=cooked.parent.parent
    (game/'Binaries').mkdir()
    (game/'Binaries/TFOC.exe').touch()
    target=cooked/FRONT
    backup=FRONT+'.foc-preview03.previous.084d889c25b0'
    shutil.copyfile(BASE/backup,cooked/backup)
    original=BASE/FRONT
    if digest(original.read_bytes())!=RELEASE:original=here/'local/baseline.xxx'
    assert digest(original.read_bytes())==RELEASE
    shutil.copyfile(original,target)
    env=dict(os.environ,FOC_COOKED=str(cooked),FOC_STEAM_LOGS=str(logs),PYTHONIOENCODING='utf8')
    def run(action,ok):
        run=subprocess.run([sys.executable,'check.py',action],cwd=work,env=env,capture_output=True,timeout=60)
        row=json.loads(run.stdout.splitlines()[-1])
        assert (run.returncode==0)==ok,(row,run.stderr[-300:])
        if not ok:assert row['before']==row['after']
        return row
    log.write_text('[2026-01-01 01:00:00] AppID 213120 adding PID 22 as a tracked process\n')
    assert run('install',False)['error']=='GameRunning'
    log.write_text('')
    # This subprocess targets only the disposable test tree. Never start Steam.
    result=run('install',True)
    assert result['after']==result['sha256']!=RELEASE
    assert run('install',True)['status']=='already_installed'
    dev=target.read_bytes()
    target.write_bytes(dev+b'test')
    assert run('restore',False)['error']=='ValueError'
    target.write_bytes(dev)
    assert run('restore',True)['after']==RELEASE
    assert target.read_bytes()==original.read_bytes()
    trace=root/'trace.log'
    trace.write_bytes(b'[FOCQA] timeout\n')
    proc=subprocess.Popen([sys.executable,'diagnose.py','--watch','4','--trace',str(trace)],
                          cwd=work,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    try:
        for _ in range(80):
            output=work/'local/diagnostics.jsonl'
            if output.exists() and 'timeout' in output.read_text('utf8'):break
            time.sleep(.05)
        time.sleep(.25)
        with trace.open('ab') as f:f.write(b'[FOCQA] friends_')
        time.sleep(.65)
        with trace.open('ab') as f:f.write(b'ready\n[FOCQA] private\n')
        log.write_text('[2026-01-01 01:00:00] AppID 213120 adding PID 22 as a tracked process\n')
        time.sleep(.65)
        with log.open('ab') as f:f.write(b'[2026-01-01 01:00:07] AppID 213120 no longer tracking PID 22, exit code 0\n')
        stdout,stderr=proc.communicate(timeout=10)
        assert proc.returncode==0,stderr
        live=[r for r in map(json.loads,output.read_text('utf8').splitlines()) if r['source']=='live']
        assert [r['phase'] for r in live if r['event']=='native']==['friends_ready']
        assert [r['seconds'] for r in live if r['event']=='process_exit']==[7]
    finally:
        if proc.poll() is None:proc.kill();proc.wait()
    print('PASS: active game refusal, install, foreign file refusal, restore, split log events, session duration')
