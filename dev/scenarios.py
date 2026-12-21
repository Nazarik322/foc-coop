"""Rehearse the generated AVM1 against synthetic data. No live Steam access."""
from test_panel import *
from diagnose import phases, process_events

def press(s,n):
    s.invoke(s.panel['slot'+str(n)],'onRelease',[])

def simulate():
    cases=Counter()
    def record(s,name):
        assert len(list(phases(('\n'.join(s.traces)).encode())))==len(s.traces)
        cases[name]+=1
        return dict(source='simulation',scenario=name,actions=s.log,events=s.traces)
    for ru in (False,True):
        for delay in (1201,2100,7999,8000):
            s=State(ru);s.load();s.answers=[True,True,True];s.click()
            live(s,[0]);s.frame(delay)
            assert s.panel['canInvite']
            s.click();s.click()
            assert s.log==['check','check','lobby','check','friends']
            yield record(s,'friends_after_confirmation')
        s=State(ru);live(s,[0]);s.load();s.states.clear();s.click()
        assert not s.log
        yield record(s,'lost_lobby_before_click')
        s=State(ru);live(s,[0]);s.load()
        live(s,[0,1]);press(s,1)
        assert not s.log and 'fcFriendsHost' not in s.root
        yield record(s,'slot_taken_before_click')
        s=State(ru);live(s,[0]);s.load();s.answers=[True];s.click()
        host=s.root['fcFriendsHost']
        s.invoke(host,'onLoadComplete',[])
        live(s,[0,1,2,3]);s.frame()
        s.invoke(host,'onEnterFrame',[])
        assert s.log[-1]=='focus_restored' and s.screen['_alpha']==100
        yield record(s,'full_while_open')
        for n in range(1,4):
            for action in ('complete','error','timeout','lost_host','leave','offline','full','connecting','denied','guest','duplicate'):
                s=State(ru);live(s,[0]);s.load()
                s.answers=[action!='denied']
                if action=='full':live(s,[0,1,2,3])
                if action=='connecting':
                    live(s,[0,1,2,3]);s.players[3]['IsConnecting']=True
                if action=='guest':s.states['<CurrentGame:IsHost>']=False
                if action=='duplicate':live(s,[0,0])
                press(s,n)
                if action in ('full','connecting','denied','guest','duplicate'):
                    assert 'fcFriendsHost' not in s.root and 'friends' not in s.log
                else:
                    host=s.root['fcFriendsHost']
                    assert s.log==['check','friends']
                    s.frame(2400);s.click()
                    assert s.log==['check','friends']
                    if action=='complete':
                        s.invoke(host,'onLoadComplete',[])
                        ui=host['onlineFriendsMenu_mc']
                        assert ui['parentMenu'] is s.screen and ui['hideContainer'] is s.panel
                        assert ui['allowInvites'] is True and s.screen['_alpha']==0
                        s.timer+=8500;s.invoke(host,'onEnterFrame',[])
                        assert 'fcFriendsHost' in s.root
                        # The stock movie restores its parent then removes its loader.
                        ui['hideContainer']['_parent']['_alpha']=100
                        s.invoke(host,'removeMovieClip',[])
                    elif action=='error':s.invoke(host,'onLoadError',[])
                    else:
                        if action=='lost_host':s.states['<CurrentGame:IsHost>']=False
                        if action=='leave':s.g['fcBrowse']=False
                        if action=='offline':s.states.clear()
                        if action=='timeout':s.timer+=8100
                        s.invoke(host,'onEnterFrame',[])
                    assert 'fcFriendsHost' not in s.root and s.screen['_alpha']==100
                    s.invoke(host,'onLoadComplete',[])
                    assert s.screen['_alpha']==100
                yield record(s,'friends_'+action)
        for idx in range(13):
            for event in ('launch','defer','locked','changed','expired','guest','network','mismatch','bounce','closed'):
                s=State(ru);s.load();s.screen['mapList_mc']['selectedIndex']=idx
                press(s,0);assert not s.log
                s.answers=[False];s.click()
                s.frame(4000);press(s,0);s.frame(4200)
                assert s.log==['check','login']
                press(s,0)
                if event=='guest':live(s,[0,1]);s.states['<CurrentGame:IsHost>']=False
                if event=='network':s.states['<CurrentGame:GameTeamStatus>']='GTS_TeamGame'
                if event=='locked':s.screen['mapAvailabilityArr'][idx]='locked'
                if event=='changed':s.screen['mapList_mc']['selectedIndex']=(idx+1)%13
                if event=='mismatch':s.maps[idx]='different'
                if event=='closed':s.g['fcBrowse']=False
                if event=='defer':s.login_pending=True
                s.timer+=100 if event=='bounce' else 6100 if event=='expired' else 1200
                press(s,0)
                if event in ('launch','defer'):
                    assert s.screen['LaunchURL']==s.maps[idx]
                    assert s.log[-1]==('solo' if event=='launch' else 'deferred')
                    press(s,0);assert len(s.log)==3
                else:assert s.log==['check','login']
                yield record(s,'chapter_'+event)
        for first in (False,True):
            s=State(ru);s.load();s.answers=[first]+([True] if first else [])
            s.click();s.frame();s.frame()
            assert s.traces.count('[FOCQA] waiting')==1
            s.frame(6200);s.frame()
            assert s.traces.count('[FOCQA] timeout')==1
            s.answers=[True];s.click()
            assert s.log[-1]=='campaign'
            s.frame(8100);s.answers=[False];s.click()
            assert s.log[-1]=='login'
            yield record(s,'retry')
    print('SCENARIOS',sum(cases.values()))

def check_logs():
    data=(b'[2026-01-01 01:00:00] AppID 213120 adding PID 22 as a tracked process "private"\n'
          b'[2026-01-01 01:00:01] AppID 2131200 no longer tracking PID 22, exit code 1\n'
          b'[2026-01-01 01:00:04] AppID 213120 no longer tracking PID 22, exit code -1\n')
    rows=list(process_events(data))
    assert len(rows)==2 and rows[-1]['seconds']==4 and rows[-1]['exit_code']==-1
    assert 'private' not in str(rows)
    assert list(phases(b'[FOCQA] secret\n[FOCQA] friends_ready\n'))==['friends_ready']
    print('LOG FILTER OK')

if __name__=='__main__':
    check_logs()
    out=Path(__file__).parent/'local';out.mkdir(exist_ok=True)
    rows=list(simulate())
    (out/'simulated.jsonl').write_text(''.join(json.dumps(row)+'\n' for row in rows),'utf8')
