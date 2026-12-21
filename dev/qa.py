"""Single read-only game audit. Writes only under dev/local and temporary test folders."""
import datetime as dt
import json
import os
import subprocess
import sys
from pathlib import Path

HERE=Path(__file__).resolve().parent
OUT=HERE/'local'

def run(*args):
    p=subprocess.run([sys.executable,*args],cwd=HERE,capture_output=True,timeout=180,
                     env=dict(os.environ,PYTHONIOENCODING='utf8'),encoding='utf8',errors='replace')
    if p.returncode:
        print((p.stderr or p.stdout)[-1200:],file=sys.stderr)
        raise RuntimeError(args[0])
    return p.stdout.splitlines()

def main():
    OUT.mkdir(exist_ok=True)
    report={'observed_utc':dt.datetime.now(dt.timezone.utc).isoformat(),'status':'incomplete'}
    try:
        events=[json.loads(line) for line in run('diagnose.py')]
        report['observations']=events
        checks=json.loads(run('check.py','verify')[-1])
        report['checks']=checks
        report['simulation']=json.loads(run('replay.py')[-1])
        run('test_wait.py')
        report['isolated_wait']='passed'
        run('test_deploy.py')
        report['isolated_deploy']='passed'
        final=json.loads(run('diagnose.py')[0])
        if final['sha256']!=events[0]['sha256'] or final['sha256']!=checks['before']:
            raise RuntimeError('menu changed during audit')
        report['status']='passed'
        print('Checks passed. Online play was not tested.')
        return 0
    except (RuntimeError,subprocess.TimeoutExpired,OSError,ValueError,KeyError) as exc:
        report['failure']=str(exc) if isinstance(exc,RuntimeError) else type(exc).__name__
        print('Audit incomplete:',report['failure'],file=sys.stderr)
        return 1
    finally:
        tmp=OUT/('audit-%d.tmp'%os.getpid())
        tmp.write_text(json.dumps(report,indent=2),'utf8')
        tmp.replace(OUT/'audit.json')
        print(OUT/'audit.json')

if __name__=='__main__':sys.exit(main())
