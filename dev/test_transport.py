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

def write(d, name, text):
    tmp = d/(name+'.tmp')
    tmp.write_text(text,encoding='ascii')
    tmp.replace(d/name)

def exchange(client, port, server, marker):
    for _ in range(12):
        client.sendto(marker,(LOCAL,port))
        try:
            data, addr = server.recvfrom(2048)
            assert data==marker and addr[0]==LOCAL
            server.sendto(b'reply'+data,addr)
            assert client.recvfrom(2048)==(b'reply'+marker,(LOCAL,port))
            return
        except socket.timeout:
            pass
    raise TimeoutError('No UDP round trip')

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
        env['FOC_MOCK_REJECT_FIRST_GO']='1'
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
                state = wait(host,lambda s:not (host/'mission.cmd').exists() and 'go' in s)
                assert not state['go'] and state['gamePort']=='0'
            for seq,sock in enumerate((server,second),1):
                mapname = 'L0%d_Test'%seq
                gameport = sock.getsockname()[1]
                message = f'{lobby} {seq} {gameport} {mapname}'
                write(host,'mission.cmd',message)
                token = f'{seq}|{mapname}'
                if seq==1:
                    wait(host,lambda s:'metadata rejected' in (host/'relay.log').read_text(errors='replace'))
                    assert not status(host)['go'] and not status(guest)['go']
                    write(host,'mission.cmd',message)
                wait(host,lambda s:s.get('go')==token and s.get('gamePort')==str(gameport))
                wait(guest,lambda s:s.get('go')==token)
                write(host,'mission.cmd',f'{lobby} {seq} 7000 L09_Stale')
                wait(host,lambda s:not (host/'mission.cmd').exists() and s.get('go')==token)
                exchange(client,port,sock,token.encode()+bytes(range(256))*4)
            with udp() as newcomer, udp() as free:
                lateport = free.getsockname()[1]
                free.close()
                late = start('late',76561198000001003,'join',lobby,str(lateport))
                wait(late,lambda s:s.get('go')==token)
                wait(host,lambda s:s.get('peers')=='2')
                exchange(newcomer,lateport,second,b'late guest')
                exchange(client,port,second,b'first guest')
                write(late,'relay.cmd','quit')
                assert processes[2].wait(timeout=8)==0
                wait(host,lambda s:s.get('peers')=='1')
                exchange(client,port,second,b'still here')
            write(host,'relay.cmd',f'stop {processes[0].pid}')
            for p in processes:
                assert p.wait(timeout=10)==0
            assert 'host left' in status(guest)['state']
            print('PASS: mock lobby, rejection/retry, stale commands, two maps, UDP, late join, departures')
    finally:
        for p in processes:
            if p.poll() is None:
                p.terminate()
                p.wait(timeout=5)

if __name__=='__main__':
    if not __debug__:raise RuntimeError('Enable assertions')
    with tempfile.TemporaryDirectory() as d:
        test(Path(sys.argv[1] if len(sys.argv)>1 else '.').resolve(),Path(d))
