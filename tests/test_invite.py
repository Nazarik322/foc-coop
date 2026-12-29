"""Windows. Simulate 503/333 callbacks in isolated mock processes. No invitation calls."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

from test_transport import udp, wait, write, status, vote


def test(root, tmp):
    build = root/'relay/build'
    mock = build/'mock/steam_api.dll'
    if b'FOC_MOCK_CALLBACKS' not in mock.read_bytes():
        raise RuntimeError('Build the callback fixture DLL first')
    processes = []
    host_id = 76561198000003001
    guest_id = host_id+1

    def start(name, ident, *args, flag=None):
        d = tmp/name
        d.mkdir()
        exe = d/'FoCRelay.exe'
        shutil.copyfile(build/exe.name, exe)
        shutil.copyfile(mock, d/'steam_api.dll')
        env = dict(os.environ, TEMP=str(tmp), TMP=str(tmp), FOC_MOCK_STEAMID=str(ident),
                   FOC_MOCK_NAME=name+'|mock', FOC_MOCK_CALLBACKS='1')
        if flag: env[flag] = "1"
        processes.append(subprocess.Popen([exe,*args], cwd=d, env=env,
                                          creationflags=subprocess.CREATE_NO_WINDOW))
        return d

    def listener(name, ident):
        with udp() as s:
            port = str(s.getsockname()[1])
        d = start(name,ident,'join','wait',port)
        wait(d,lambda s:s.get('state')=='waiting for invitation')
        return d

    def event(d, cb, lobby, app=213120):
        write(d,'callback.mock',f'{cb} {host_id} {lobby} {app}')
        wait(d,lambda s:not (d/'callback.mock').exists())

    try:
        for flag, reason in [('OTHER','wrong Steam AppID'), ('OFFLINE','Steam offline'),
                             ('NOLICENSE','Steam license unavailable')]:
            d = start(flag,host_id,'host','0','4','Story','-','private',flag='FOC_TEST_'+flag)
            assert processes[-1].wait(timeout=8)==7
            assert status(d)['state']==reason and status(d)['lobby']=='0'
            assert not (d/'steam_appid.txt').exists()
        processes.clear()  # all negative fixtures exited with code 7
        host = start('host',host_id,'host','0','4','Story','-','private')
        lobby = wait(host,lambda s:int(s.get('lobby',0))>0)['lobby']
        guest = listener('guest',guest_id)
        roster = host/'friends.txt'
        wait(host,lambda s:roster.is_file() and f'{guest_id}|guest mock' in roster.read_text('utf8').splitlines())
        assert status(host)['inviteResult']==''
        write(host,'relay.cmd','invite')
        dialog = host/'dialog.mock'
        wait(host,lambda s:dialog.exists() and dialog.read_text()==lobby)
        event(guest,503,lobby,480)
        assert status(guest)['pendingLobby']=='0'
        event(guest,503,lobby)
        s = wait(guest,lambda s:s.get('pendingLobby')==lobby)
        assert s['pendingName']=='host mock' and s['lobby']=='0'
        write(guest,'relay.cmd',f'accept {int(lobby)+1}')
        wait(guest,lambda s:not (guest/'relay.cmd').exists())
        time.sleep(.2)
        assert status(guest)['lobby']=='0' and status(guest)['pendingLobby']==lobby
        write(guest,'relay.cmd','accept '+lobby)
        wait(guest,lambda s:s.get('lobby')==lobby and s['pendingLobby']=='0')
        wait(host,lambda s:s.get('peers')=='1' and str(guest_id) not in roster.read_text('utf8'))
        overlay = listener('overlay',guest_id+1)
        for i, (tag, mode) in enumerate([('1','Escalation'),('0','Story')]):
            wrong = int(lobby)+100+i
            fake = tmp/'foc_mock_steam'/'lobbies'/f'{wrong}.txt'
            fake.write_text(f'owner={host_id}\nmember={host_id}\nfoccoop={tag}\nmode={mode}\n', 'ascii')
            event(overlay,333,wrong)
            # The two rejections have identical status. Wait for this attempt's
            # completion after LeaveLobby, not the preceding status snapshot.
            wait(overlay,lambda s:s.get('state')=='incompatible lobby' and s.get('lobby')=='0'
                 and (overlay/'relay.log').read_text(errors='replace').count('state: incompatible lobby')>=i+1)
            assert f'member={guest_id+1}' not in fake.read_text()
        event(overlay,333,lobby)
        wait(overlay,lambda s:s.get('lobby')==lobby)
        wait(host,lambda s:s.get('peers')=='2')
        fourth = listener('fourth',guest_id+2)
        event(fourth,333,lobby)
        wait(fourth,lambda s:s.get('lobby')==lobby)
        wait(host,lambda s:s.get('peers')=='3')
        for chapter in ('1','0','13'):
            write(host,'chapter.cmd',lobby+' '+chapter)
            for slot,peer in enumerate((host,guest,overlay,fourth)):
                observed=wait(peer,lambda s:s.get('chapter')==chapter)
                assert observed['selfSlot']==str(slot)
                assert observed['readyMask']==('0' if chapter=='0' else '1')
            if chapter=='0':
                vote(guest)
                wait(guest,lambda s:not (guest/'relay.cmd').exists())
                continue
            for peer in (guest,overlay,fourth):
                vote(peer)
            for peer in (host,guest,overlay,fourth):
                wait(peer,lambda s:s.get('readyMask')=='15' and all(int(s['ping'+str(i)])>=0 for i in range(1,4)))
        # Same chapter but different difficulty invalidates previous votes.
        for difficulty in (1,3):
            write(host,'chapter.cmd',lobby+' 13 '+str(difficulty))
            for peer in (host,guest,overlay,fourth):
                observed=wait(peer,lambda s:s.get('difficulty')==str(difficulty))
                assert observed['readyMask']=='1' and observed['chapter']=='13'
            assert int(observed['writtenAt'])>0
            # A click left in the queue while the host changed difficulty is stale.
            old=int(observed['chapterRev'])-1
            write(guest,'relay.cmd',f'ready 1 {lobby} {old}')
            wait(guest,lambda s:not (guest/'relay.cmd').exists())
            for peer in (overlay,fourth):
                vote(peer)
            wait(host,lambda s:s.get('readyMask')=='13')
            vote(guest)
            wait(host,lambda s:s.get('readyMask')=='15')
        vote(guest,False)
        wait(host,lambda s:s.get('readyMask')=='13')
        # No diagnostic data before opt-in. The host can receive only
        # structured counters from the particular guest that consented.
        assert not list(host.glob('FoC-*.log'))
        write(host,'relay.cmd','metrics on')
        wait(host,lambda s:s.get('metrics')=='1')
        wait(host,lambda s:bool(list(host.glob('FoC-*-slot1-*.log'))))
        assert not list(host.glob('FoC-*-slot2-*.log'))
        assert not list(guest.glob('FoC-*-local0-*.log'))
        write(guest,'relay.cmd','metrics on')
        wait(guest,lambda s:s.get('metrics')=='1')
        wait(host,lambda s:bool(list(host.glob('FoC-*-slot2-*.log'))))
        log=next(host.glob('FoC-*-slot2-*.log'))
        def labels(folder, slot):
            return {tag for path in folder.glob(f'FoC-*-{slot}-*.log')
                    for tag in re.findall(r' run=([0-9a-f]{32}) ',path.read_text())}
        wait(guest,lambda s:bool(labels(guest,'local0')))
        consented = labels(host,'slot1')
        assert len(consented) == 1 and consented == labels(host,'slot2') == labels(guest,'local0')
        assert not list(host.glob('FoC-*-slot3-*.log'))
        assert not list(host.glob('FoC-*-slot4-*.log'))
        write(guest,'relay.cmd','metrics off')
        wait(guest,lambda s:s.get('metrics')=='0')
        time.sleep(1.2)
        data=log.read_text()
        local_log=next(guest.glob('FoC-*-local0-*.log'))
        local_data=local_log.read_text()
        assert 'player=2' in data and 'chapter=13' in data and 'guest' not in data and str(guest_id) not in data
        time.sleep(1.4)
        assert data==log.read_text() and local_data and local_data==local_log.read_text()
        # A stale roster must not remove a different player. Guest cannot kick.
        write(host,'relay.cmd',f'kick 3 {guest_id}')
        write(guest,'relay.cmd',f'kick 3 {guest_id+2}')
        for peer in (host,guest):
            wait(peer,lambda s:not (peer/'relay.cmd').exists())
        assert status(host)['peers']=='3'
        write(host,'relay.cmd',f'kick 3 {guest_id+2}')
        wait(host,lambda s:s.get('peers')=='2' and s.get('readyMask')=='5')
        wait(fourth,lambda s:'removed by host' in s.get('state',''))
        # Issue a real relay mission in this isolated mock lobby. One guest
        # can opt in while a second remains entirely absent from the log.
        vote(guest)
        wait(host,lambda s:s.get('readyMask')=='7')
        with udp() as game:
            write(host,'mission.cmd',f'{lobby} 1 {game.getsockname()[1]} L13_Test')
            wait(guest,lambda s:s.get('go')=='1|L13_Test')
            write(guest,'relay.cmd','metrics frame 1 32 41 1 4 5 256 1')
            wait(guest,lambda s:not (guest/'relay.cmd').exists())
            assert data==log.read_text() # still disabled
            write(guest,'relay.cmd','metrics on')
            wait(guest,lambda s:s.get('metrics')=='1')
            wait(host,lambda s:log.stat().st_size>len(data))
            label = ' run=' + next(iter(consented)) + ' '
            wait(guest,lambda s:label in local_log.read_text()[len(local_data):])
            for invalid in ['metrics frame 2 32 42 1 4 5 256 1','metrics frame 1 32 43 1 4 99 256 1',
                            'metrics frame 1 32 44 1 4 5 256 1 arbitrary']:
                write(guest,'relay.cmd',invalid)
                wait(guest,lambda s:not (guest/'relay.cmd').exists())
            time.sleep(1.3)
            assert 'epoch=' not in log.read_text()
            write(guest,'relay.cmd','metrics frame 1 32 45 1 4 5 256 1')
            row='epoch=32 seq=45 release=1 obj=2 markers=4 actions=255 flags=1'
            wait(host,lambda s:row in log.read_text() and s.get('loadedMask')=='3' and s.get('ackEpoch1')=='32')
            assert not list(host.glob('FoC-*-slot3-*.log'))
            wait(host,lambda s:s.get('loadedMask')=='1',timeout=12) # no more game ACKs
            assert 'epoch=' not in log.read_text().splitlines()[-1]
            write(guest,'relay.cmd','metrics off')
            wait(guest,lambda s:s.get('metrics')=='0')
            write(guest,'relay.cmd','metrics loaded 1 77')
            wait(host,lambda s:s.get('ackEpoch1')=='77' and s.get('loadedMask')=='3')
            print('PASS: shared run, consent/revocation, expired readiness, stale mission, invalid sample')
        assert not list(tmp.rglob('*.invite'))
        write(host,'relay.cmd','quit')
        for process in processes:
            assert process.wait(timeout=10)==0
        assert not roster.exists()
        print('PASS: app/login/license checks, dialog request, four mock members, RTT, opt-in telemetry/revocation, ready/reset/cancel, slot-safe removal, private roster, pending-only 503, exact accept, overlay 333, incompatible lobby rejection')
    finally:
        for process in processes:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=5)


if __name__=='__main__':
    if not __debug__:raise RuntimeError('Enable assertions')
    with tempfile.TemporaryDirectory() as d:
        test(Path(sys.argv[1] if len(sys.argv)>1 else '.').resolve(),Path(d))
