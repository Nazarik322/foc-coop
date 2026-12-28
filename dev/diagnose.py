"""Read-only FoC checks. No process control, Steam API calls or screen capture."""
import argparse, datetime as dt, json, os, re, sys, time
from pathlib import Path
from foc_panel import BASE, FRONT, Package, digest, unpack, u

RELEASE = '3e19a89077565e6098d35694e85c057dcb5272f3a502a9d5502075c16266db72'
MOVIE = 'bc18e68bc59fefa4a5aa8abb6ef06acc629a32fcf7992ecd2afe0841fc9bc590'
PHASES = frozenset('panel slot click party login campaign waiting timeout host guest full denied selected solo_start online friends_open friends_error friends_ready'.split())
PHASES |= {'map_request','map_seen','map_ack','map_timeout','map_current'}
PHASES |= {'start_armed','start_request','start_timeout','countdown'}
PHASES |= {'host_countdown','guest_countdown'}
PHASES |= {'join_picker','campaign_seen'}
MARKER = re.compile(rb'\[FOCQA\] ([a-z_]+)(?:\s|$)')
STEAM = re.compile(rb'^\[(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)\] AppID 213120 (?:adding PID (\d+) as a tracked process|no longer tracking PID (\d+), exit code (-?\d+)\b)')

def tail(path,cap=1024*1024):
    with path.open('rb') as f:
        end=f.seek(0,2)
        f.seek(max(0,end-cap))
        if end>cap:f.readline()
        return f.read(cap)

def process_events(data,started=None):
    if started is None:started={}
    for line in data.splitlines():
        m=STEAM.match(line)
        if not m:continue
        stamp,pid,end,code=m.groups()
        try:when=dt.datetime.fromisoformat(stamp.decode())
        except ValueError:continue
        if pid:
            started[pid]=when
            yield dict(event='process_start',time=when.isoformat())
        else:
            item=dict(event='process_exit',time=when.isoformat(),exit_code=int(code))
            if end in started:
                delta=(when-started.pop(end)).total_seconds()
                if delta>=0:item['seconds']=int(delta)
            yield item

def phases(data):
    for raw in MARKER.findall(data):
        key=raw.decode()
        if key in PHASES:yield key

def inspect_game(root):
    cooked=root/'TransGame'/'CookedPC'
    if not (root/'Binaries'/'TFOC.exe').is_file():raise ValueError('Missing TFOC.exe')
    raw=(cooked/FRONT).read_bytes()
    sha=digest(raw)
    if sha!=RELEASE:
        manifest=Path(__file__).parent/'local'/'installed.json'
        if manifest.is_file():
            saved=json.loads(manifest.read_text('utf8'))
            if sha==saved['sha256'] and digest(Package(unpack(raw)).obj(317)[228:-752])==saved['movie_sha256']:
                return dict(event='install',status='verified',front_end='DEV',sha256=sha,movie_sha256=saved['movie_sha256'])
        return dict(event='install',status='unverified',sha256=sha)
    obj=Package(unpack(raw)).obj(317)
    movie=obj[228:228+u(obj,224)]
    if digest(movie)!=MOVIE:raise ValueError('Unexpected front-end movie')
    return dict(event='install',status='verified',front_end='0.6.6',sha256=sha,movie_sha256=MOVIE)

def collect(root,logs,native):
    yield inspect_game(root)
    process=logs/'gameprocess_log.txt'
    if process.is_file():
        active={}
        events=list(process_events(tail(process),active))
        yield from events[-4:]
        if events:
            yield dict(event='steam_tracking',active=bool(active))
    else:yield dict(event='process_history_unavailable')
    overlay=logs/'gameoverlay_renderer.txt'
    if overlay.is_file():
        data=tail(overlay)
        sessions=re.split(rb'\bGameID = ',data)
        if len(sessions)>1 and sessions[-1].startswith(b'213120,'):
            yield dict(event='last_overlay_log',renderer_created=b'Creating D3D9 renderer' in sessions[-1])
    found=False
    for path in native:
        if not path.is_file():continue
        for key in list(phases(tail(path)))[-64:]:
            found=True
            yield dict(event='native',phase=key)
    if not found:yield dict(event='native_trace_unavailable',lobby='unknown')

def watch(paths,seconds):
    # Start at EOF. Never replay a previous launch as a live test.
    positions={}
    sessions={}
    for path in paths:
        if path.is_file():
            st=path.stat()
            positions[path]=(st.st_ino,st.st_size,b'')
    until=time.monotonic()+seconds
    while time.monotonic()<until:
        for path,kind in paths.items():
            try:
                with path.open('rb') as f:
                    st=os.fstat(f.fileno())
                    ino,pos,carry=positions.get(path,(st.st_ino,0,b''))
                    if ino!=st.st_ino or pos>st.st_size:
                        pos,carry=0,b''
                        sessions.pop(path,None)
                    f.seek(pos)
                    block=carry+f.read(262144)
                    lines,_,rest=block.rpartition(b'\n')
                    positions[path]=(st.st_ino,f.tell(),rest[-4096:])
            except FileNotFoundError:continue
            if kind=='steam':yield from process_events(lines,sessions.setdefault(path,{}))
            else:
                for key in phases(lines):yield dict(event='native',phase=key)
        time.sleep(min(.5,max(0,until-time.monotonic())))

def main():
    if sys.argv[1:2]==['pair']:
        from pair_logs import main as compare_pair
        return compare_pair(sys.argv[2:])
    parser=argparse.ArgumentParser(epilog="Use 'diagnose.py pair --help' to compare two offline gameplay exports.")
    parser.add_argument('--game',type=Path,default=BASE.parent.parent)
    parser.add_argument('--steam-logs',type=Path,default=Path(os.environ.get('FOC_STEAM_LOGS',BASE.parents[4]/'logs')))
    parser.add_argument('--trace',type=Path,action='append',default=[])
    parser.add_argument('--watch',type=int,default=0)
    args=parser.parse_args()
    if not 0<=args.watch<=86400:parser.error('watch must be 0..86400 seconds')
    native=args.trace or [args.game/'TransGame/Logs/Launch.log',args.game/'Binaries/Launch.log']
    folder=Path(__file__).parent/'local'
    folder.mkdir(exist_ok=True)
    failed=False
    with (folder/'diagnostics.jsonl').open('a',encoding='utf8') as out:
        def emit(row,source):
            entry=dict(observed=dt.datetime.now(dt.timezone.utc).isoformat(),source=source,**row)
            print(json.dumps(entry),file=out,flush=True)
            print(json.dumps(row),flush=True)
        try:
            for row in collect(args.game,args.steam_logs,native):
                emit(row,'snapshot')
                failed |= row.get('status')=='unverified'
            paths={p:'native' for p in native}
            paths[args.steam_logs/'gameprocess_log.txt']='steam'
            if args.watch:
                for row in watch(paths,args.watch):emit(row,'live')
        except (OSError,ValueError) as exc:
            emit(dict(event='error',kind=type(exc).__name__),'diagnostics')
            return 2
    return int(failed)

if __name__=='__main__':sys.exit(main())
