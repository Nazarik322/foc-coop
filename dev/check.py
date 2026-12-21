"""Verify, stage and optionally install an unreleased FoC UI for a single PC."""
import argparse, datetime as dt, json, os, subprocess, sys, tempfile
from pathlib import Path
from diagnose import RELEASE, process_events, tail
from foc_panel import BASE, FRONT, Package, build_panel, digest, require, unpack

HERE=Path(__file__).resolve().parent
OUT=HERE/'local'
BACKUP=OUT/'baseline.xxx'
STAGED=OUT/'development.xxx'
PREVIOUS=FRONT+'.foc-preview03.previous.084d889c25b0'

def atomic(path,blob,expected=None):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False,prefix='foc-dev-',suffix='.tmp') as tmp:
        name=Path(tmp.name)
    try:
        with name.open('wb') as f:
            f.write(blob)
            f.flush()
            os.fsync(f.fileno())
        require(digest(name.read_bytes())==digest(blob),'temporary file verification failed')
        if expected is not None:
            require(not path.is_symlink() and digest(path.read_bytes())==expected,'concurrent change')
        os.replace(name,path)
        require(digest(path.read_bytes())==digest(blob),'write verification failed')
    finally:name.unlink(missing_ok=True)

def game_closed():
    log=Path(os.environ.get('FOC_STEAM_LOGS',BASE.parents[4]/'logs'))/'gameprocess_log.txt'
    if log.is_file():
        active={}
        list(process_events(tail(log),active))
        require(not active,'Steam still tracks FoC. Close the game before deployment.')
    ps=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    result=subprocess.run([str(ps),'-NoProfile','-NonInteractive','-Command',
                           "$ErrorActionPreference='Stop';[Diagnostics.Process]::GetProcessesByName('TFOC').Length"],
                          capture_output=True,timeout=10,check=True)
    require(not result.stderr and result.stdout.strip().isdigit(),'process check unavailable')
    require(int(result.stdout)==0,'close FoC before deployment')

def baseline(target):
    raw=target.read_bytes()
    if digest(raw)!=RELEASE:raw=BACKUP.read_bytes()
    require(digest(raw)==RELEASE,'expected verified 0.6.6')
    return raw

def stage(target):
    raw=baseline(target)
    result=build_panel((BASE/PREVIOUS).read_bytes())
    from scenarios import simulate,check_logs,new,tested
    require(Package(unpack(result)).obj(317)[228:-752]==new,'movie did not match tests')
    check_logs()
    rows=list(simulate())
    require(len(rows)>=330 and sum(tested.values())>=320,'missing scenarios')
    atomic(OUT/'simulated.jsonl',''.join(json.dumps(row)+'\n' for row in rows).encode())
    # Exercise commit, mismatch detection and rollback without touching Steam.
    with tempfile.TemporaryDirectory(dir=OUT) as directory:
        probe=Path(directory)/FRONT
        probe.write_bytes(raw)
        atomic(probe,result,RELEASE)
        try:atomic(probe,raw,RELEASE)
        except ValueError as exc:require(str(exc)=='concurrent change','unexpected rejection')
        else:raise AssertionError('stale update accepted')
        atomic(probe,raw,digest(result))
        require(probe.read_bytes()==raw,'rollback mismatch')
    atomic(STAGED,result)
    record=dict(sha256=digest(result),movie_sha256=digest(new),base=RELEASE,
                simulation_count=len(rows)+sum(tested.values()),rollback='verified_copy')
    atomic(OUT/'verified.json',json.dumps(record,indent=2).encode())
    return record

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('action',nargs='?',choices=['verify','install','restore'],default='verify')
    args=parser.parse_args()
    OUT.mkdir(exist_ok=True)
    target=BASE/FRONT
    event=dict(time=dt.datetime.now(dt.timezone.utc).isoformat(),action=args.action)
    try:
        event['before']=digest(target.read_bytes())
        if args.action=='restore':
            info=json.loads((OUT/'installed.json').read_text('utf8'))
            require(info['sha256']==event['before'],'refusing to overwrite another installation')
            raw=baseline(target)
            game_closed()
            atomic(target,raw,event['before'])
        else:
            info=stage(target)
            event.update(info)
            if args.action=='install':
                require(event['before']==RELEASE,'restore baseline before changing builds')
                game_closed()
                raw=baseline(target)
                if not BACKUP.exists():atomic(BACKUP,raw)
                require(BACKUP.read_bytes()==raw,'backup mismatch')
                blob=STAGED.read_bytes()
                require(digest(blob)==info['sha256'],'staged build changed')
                game_closed()
                atomic(target,blob,RELEASE)
                try:atomic(OUT/'installed.json',json.dumps(info).encode())
                except Exception:
                    atomic(target,raw,info['sha256'])
                    raise
        event['status']='ok'
        return 0
    except (OSError,ValueError,AssertionError,subprocess.SubprocessError,KeyError) as exc:
        event.update(status='failed',error=type(exc).__name__)
        print(str(exc),file=sys.stderr)
        return 1
    finally:
        if target.is_file():event['after']=digest(target.read_bytes())
        with (OUT/'checks.jsonl').open('a',encoding='utf8') as f:print(json.dumps(event),file=f)
        print(json.dumps(event))

if __name__=='__main__':sys.exit(main())
