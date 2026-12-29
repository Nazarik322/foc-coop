"""Windows. Two real FoCRelay processes, private mock API, loopback only."""
from pathlib import Path
import os, shutil, socket, subprocess, sys, tempfile, time

LOCAL = '127.0.0.1'

def udp():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind((LOCAL, 0))
    s.settimeout(.35)
    return s

def status(d):
    try:
        return dict(x.split('=',1) for x in (d/'relay.status').read_text().splitlines() if '=' in x)
    except (OSError, UnicodeError):
        return {}

def wait(d, predicate, timeout=9):
    end = time.monotonic()+timeout
    while time.monotonic()<end:
        data = status(d)
        if predicate(data):
            return data
        time.sleep(.08)
    raise TimeoutError((d.name,status(d),(d/'relay.log').read_text(errors='replace')[-350:]))

def published(d, predicate=None, timeout=9):
    """Wait for a readable publication. A missing go field is never an empty go."""
    required = {'state','gamePort','writtenAt','go','steamGameDrops','localGameDrops'}
    return wait(d,lambda s:required.issubset(s) and (predicate is None or predicate(s)),timeout)

def check_unready(host, guest):
    # Claiming mission.cmd precedes the readiness check and status publication.
    # Reject an early start on the first readable result, even if the command
    # has not yet been logged. Never wait for a bad nonempty go to disappear.
    def rejected(s):
        if (host/'mission.cmd').exists():
            return False
        assert s['go']=='' and s['gamePort']=='0',s
        return 'mission rejected: party not ready' in (host/'relay.log').read_text(errors='replace')
    published(host,rejected)
    observed = published(guest)
    assert observed['go']=='',observed

def write(d, name, text):
    tmp = d/(name+'.tmp')
    tmp.write_text(text,encoding='ascii')
    tmp.replace(d/name)

def vote(d, ready=True):
    snapshot=wait(d,lambda s:s.get('chapterRev') and s.get('lobby'))
    write(d,'relay.cmd',f"ready {int(ready)} {snapshot['lobby']} {snapshot['chapterRev']}")

def exchange(client, port, server, marker):
    for _ in range(12):
        client.sendto(marker,(LOCAL,port))
        try:
            data, addr = server.recvfrom(65507)
            assert data==marker and addr[0]==LOCAL
            server.sendto(b'reply'+data,addr)
            assert client.recvfrom(65507)==(b'reply'+marker,(LOCAL,port))
            return
        except socket.timeout:
            pass
    raise TimeoutError('No UDP round trip')

def two_guest_rtt(server, guests):
    """Measure relay-only round trips. Both guests send before either gets its reply."""
    samples = [[], []]
    endpoints = {}
    for frame in range(60):
        start = time.perf_counter()
        packets = [bytes([index,frame])+bytes(510) for index in range(2)]
        for (sock,port),data in zip(guests,packets):
            sock.sendto(data,(LOCAL,port))
        seen = set()
        for _ in guests:
            data,addr = server.recvfrom(2048)
            index = data[0]
            assert index in (0,1) and index not in seen and data==packets[index]
            assert endpoints.setdefault(index,addr)==addr
            seen.add(index)
            server.sendto(data,addr)
        assert endpoints[0]!=endpoints[1]
        for index in (frame%2,1-frame%2):
            sock,port = guests[index]
            assert sock.recvfrom(2048)==(packets[index],(LOCAL,port))
            samples[index].append((time.perf_counter()-start)*1000)
        time.sleep(max(0,1/60-(time.perf_counter()-start)))
    for i,series in enumerate(samples):
        values = sorted(series)
        median = (values[29]+values[30])/2
        print(f'Mock guest {i+1}, 60 round trips (ms): median={median:.2f} p95={values[56]:.2f} max={values[-1]:.2f}')
    # More than one local batch on a single peer. Check eventual delivery and
    # routing without assuming any particular order between UDP sockets.
    burst = {bytes([i,frame]) for i,count in enumerate((40,1)) for frame in range(count)}
    for data in sorted(burst):
        server.sendto(data,endpoints[data[0]])
    for i,(sock,port) in enumerate(guests):
        expected = {data for data in burst if data[0]==i}
        while expected:
            data,addr = sock.recvfrom(2048)
            assert addr==(LOCAL,port) and data in expected
            expected.remove(data)
    # The mock refuses the first two attempts to queue a reliable operation.
    # Regular game packets remain independent of retries for either guest.
    events = [f'FOCK1\nSeqAct_ToggleHidden_{j} 1 L02_Test 1:{j}\n'.encode() for j in (1,2,3)]
    for event in events:
        server.sendto(event,endpoints[0])
    server.sendto(b'other guest',endpoints[1])
    assert guests[1][0].recvfrom(2048)==(b'other guest',(LOCAL,guests[1][1]))
    for event in events:
        assert guests[0][0].recvfrom(2048)==(event,(LOCAL,guests[0][1])), 'lost or reordered script event'
    print('PASS: reliable events delivered once in order after two queue refusals')

def test(root, tmp):
    build = root/'relay/build'
    mock = build/'mock/steam_api.dll'
    if b'FOC_MOCK_STEAMID' not in mock.read_bytes():
        raise RuntimeError('Test requires mock Steam API')
    processes = []
    def start(name, ident, *args):
        d = tmp/name
        d.mkdir()
        exe = d/'FoCRelay.exe'
        shutil.copyfile(build/exe.name,exe)
        shutil.copyfile(mock,d/'steam_api.dll')
        env = dict(os.environ,TEMP=str(tmp),TMP=str(tmp),FOC_MOCK_STEAMID=str(ident))
        if name=='host':
            env['FOC_MOCK_REJECT_NEW_GO']='1'
            env['FOC_MOCK_BUSY_EVENTS']='1'
        if name=='guest':
            env['FOC_MOCK_BUSY_VOTE']='1'
        processes.append(subprocess.Popen([exe,*args],cwd=d,env=env,creationflags=subprocess.CREATE_NO_WINDOW))
        return d
    try:
        with udp() as server, udp() as client, udp() as second, udp() as reservation:
            port = reservation.getsockname()[1]
            host = start('host',76561198000001001,'host','0','4','Story','-','private')
            lobby = wait(host,lambda s:int(s.get('lobby',0))>0)['lobby']
            reservation.close()
            guest = start('guest',76561198000001002,'join',lobby,str(port))
            wait(guest,lambda s:s.get('lobby')==lobby)
            wait(host,lambda s:s.get('peers')=='1')
            write(host,'relay.cmd',f'stop {processes[1].pid}')
            wait(host,lambda s:not (host/'relay.cmd').exists())
            for bad in ['0 1 7000 L01','%s 1 0 L01'%lobby,'%s 1 7000 invalid'%lobby]:
                write(host,'mission.cmd',bad)
                state = published(host,lambda s:not (host/'mission.cmd').exists())
                assert not state['go'] and state['gamePort']=='0'
            write(host,'chapter.cmd',lobby+' 1')
            wait(guest,lambda s:s.get('chapter')=='1')
            write(host,'mission.cmd',f'{lobby} 1 7000 L01_Early')
            check_unready(host,guest)
            vote(guest)
            wait(host,lambda s:s.get('readyMask')=='3')
            assert (guest/'ready.mock').read_text()=='6', 'vote failed to survive six queue refusals'
            lobby_data = tmp/'foc_mock_steam'/'lobbies'/f'{lobby}.txt'
            previous = {'port':'0', 'map':'-', 'go':''}
            for seq,sock in enumerate((server,second),1):
                mapname = 'L0%d_Test'%seq
                gameport = sock.getsockname()[1]
                message = f'{lobby} {seq} {gameport} {mapname}'
                write(host,'mission.cmd',message)
                token = f'{seq}|{mapname}'
                rolled_back = published(host,lambda s:(host/'relay.log').read_text(errors='replace').count('metadata rejected')>=seq)
                actual = dict(item.split('=',1) for item in lobby_data.read_text().splitlines() if '=' in item)
                assert {k:actual[k] for k in previous} == previous, 'partial mission metadata'
                assert rolled_back['go']==published(guest)['go']==previous['go']
                if seq==2:
                    exchange(client,port,server,b'old mission survives failed switch')
                write(host,'mission.cmd',message)
                wait(host,lambda s:s.get('go')==token and s.get('gamePort')==str(gameport))
                wait(guest,lambda s:s.get('go')==token)
                previous = {'port':str(gameport), 'map':mapname, 'go':token}
                write(host,'mission.cmd',f'{lobby} {seq} 7000 L09_Stale')
                wait(host,lambda s:not (host/'mission.cmd').exists() and s.get('go')==token)
                exchange(client,port,sock,token.encode()+bytes(range(256))*4)
            # A local datagram larger than 2048 bytes used to disappear at
            # recvfrom without a send, a reply or a drop counter.
            exchange(client,port,second,bytes(range(256))*12)
            # The matchmaker may hand the guest a previous state during travel.
            original = lobby_data.read_text()
            write(lobby_data.parent,lobby_data.name,original.replace('go='+token,'go=1|L01_Stale'))
            stamp = int(published(guest)['writtenAt'])
            observed = published(guest,lambda s:((int(s['writtenAt'])-stamp)&0xffffffff)>1200)
            assert observed['go']==token, 'guest accepted an old mission'
            write(lobby_data.parent,lobby_data.name,original)
            with udp() as newcomer, udp() as free:
                lateport = free.getsockname()[1]
                free.close()
                late = start('late',76561198000001003,'join',lobby,str(lateport))
                wait(late,lambda s:s.get('go')==token)
                wait(host,lambda s:s.get('peers')=='2')
                exchange(newcomer,lateport,second,b'late guest')
                exchange(client,port,second,b'first guest')
                two_guest_rtt(second,[(client,port),(newcomer,lateport)])
                write(late,'relay.cmd','quit')
                assert processes[2].wait(timeout=8)==0
                terminal = published(late)
                assert 'member' not in terminal and 'readyMask' not in terminal, 'terminal status kept a live roster'
                wait(host,lambda s:s.get('peers')=='1')
                exchange(client,port,second,b'still here')
            write(host,'relay.cmd',f'stop {processes[0].pid}')
            for p in processes:
                assert p.wait(timeout=10)==0
            assert 'host left' in published(guest)['state']
            for relay in (host,guest,late):
                stats = published(relay)
                assert stats['steamGameDrops']=='0' and stats['localGameDrops']=='0',stats
            solo = start('solo',76561198000001004,'host','0','4','Story','-','private')
            lobby = wait(solo,lambda s:int(s.get('lobby',0))>0)['lobby']
            write(solo,'chapter.cmd',lobby+' 1')
            wait(solo,lambda s:s.get('readyMask')=='1' and s.get('peers')=='0')
            write(solo,'mission.cmd',f'{lobby} 1 {server.getsockname()[1]} L01_Solo')
            wait(solo,lambda s:s.get('go')=='1|L01_Solo')
            write(solo,'relay.cmd','quit')
            assert processes[-1].wait(timeout=8)==0
            # A late datagram from the previous game must not register an
            # endpoint or switch the invitation listener to "connected".
            with udp() as old, udp() as reserve:
                reserved = reserve.getsockname()[1]
                reserve.close()
                listener = start('listener',76561198000001005,'join','wait',str(reserved))
                wait(listener,lambda s:s.get('state')=='waiting for invitation')
                old.sendto(b'delayed packet from previous game',(LOCAL,reserved))
                observed = wait(listener,lambda s:s.get('steamGameDrops')=='1' or
                                s.get('state','').startswith('connected'))
                assert observed['state']=='waiting for invitation' and observed['host']=='0',observed
                assert observed['steamGameDrops']=='1' and observed['tx']==observed['rx']=='0',observed
                write(listener,'relay.cmd','quit')
                assert processes[-1].wait(timeout=8)==0
                print('PASS: stale local traffic did not take over a waiting listener')
            print('PASS: solo, unready rejection, rollback, stale missions, large UDP, late join and departures')
    finally:
        for p in processes:
            if p.poll() is None:
                p.terminate()
                p.wait(timeout=5)

if __name__=='__main__':
    if not __debug__:raise RuntimeError('Enable assertions')
    with tempfile.TemporaryDirectory() as d:
        test(Path(sys.argv[1] if len(sys.argv)>1 else '.').resolve(),Path(d))
