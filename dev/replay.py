"""Replay handlers from a verified menu package. All engine calls are simulated."""
from pathlib import Path
import json
from diagnose import RELEASE, MOVIE
from menu_vm import BASE, FRONT, State, digest, unpack, Package, tag_seq, h, decode, single, live, require

LOCAL=Path(__file__).parent/'local'

def extract(raw,sha,expected_movie):
    require(digest(raw)==sha,'unrecognized package')
    movie=bytes(Package(unpack(raw)).obj(317)[228:-752])
    require(digest(movie)==expected_movie,'unexpected movie')
    actions={}
    for kind,start,end in tag_seq(movie,21,len(movie)):
        if kind!=39:continue
        ident=h(movie,start)
        if ident not in (363,381):continue
        require(ident not in actions,'duplicate sprite')
        # Only the initialization frame contains these handlers.
        a,b=next((x,y) for k,x,y in tag_seq(movie,start+4,end) if k==12)
        actions[ident]=decode(movie,a,b)
    chapter=actions[363]
    starts=[i-2 for i,row in enumerate(chapter) if single(row)=='fcBrowse'
            and i>=2 and single(chapter[i-2])=='_global' and chapter[i-1][1]==28]
    require(len(starts)==1 and chapter[starts[0]-1][1]==23,'ambiguous roster initializer')
    return actions[381],chapter,chapter[starts[0]:]

def replay(raw,sha,movie):
    program=extract(raw,sha,movie)
    def create():
        s=State(False,True,*program)
        s.load()
        return s
    results={}
    for name,answers in [('offline',[False]),('login_changed',[True,False]),('online',[True,True])]:
        s=create()
        s.answers=answers[:]
        s.click()
        assert s.log==['check']*len(answers)+['lobby' if all(answers) else 'login']
        s.frame(2100)
        before=s.log[:]
        s.answers=answers[:]
        s.click()
        repeated=s.log!=before
        if movie!=MOVIE:assert not repeated
        s.frame(8100)
        assert s.values()['caption']=='RETRY'
        s.answers=[True]
        s.click()
        assert s.log[-1]=='campaign'
        results[name]=dict(first=before,repeated_at_2100ms=repeated,retry=s.log[-1])
    for key,players,host in [('host',[0],True),('guest',[0,1],False),('full',[0,1,2,3],True)]:
        s=create()
        live(s,players)
        s.states['<CurrentGame:IsHost>']=host
        s.frame()
        s.answers=[True,True]
        s.click()
        if not host:assert not s.log
        if movie!=MOVIE:
            assert s.log==(['check','friends'] if key=='host' else [])
        results[key]=s.log
    s=create();s.answers=[True]*5;s.click()
    live(s,[0]);s.frame(1300)
    label=s.values()['caption']
    s.click()
    results['confirmed_at_1300ms']=dict(caption=label,actions=s.log[3:])
    if movie!=MOVIE:assert label=='FRIENDS' and s.log[3:]==['check','friends']
    s=create();live(s,[0,1]);s.frame();s.answers=[True,True]
    s.choose(2)
    if movie==MOVIE:assert not s.sent_maps and s.log==['check','check','lobby']
    else:
        assert s.sent_maps==[int(s.map_ids[2])]
        s.states['<CurrentGame:SelectedMapID>']=s.map_ids[2]
        s.frame()
        assert '[FOCQA] map_ack' in s.traces
    results['host_chapter']={'sent':len(s.sent_maps),'ack':'[FOCQA] map_ack' in s.traces}
    if movie!=MOVIE:
        s=create()
        live(s,[0,1])
        s.states.update({'<CurrentGame:SelectedMapID>':s.map_ids[0],
                         '<CurrentGame:CanHostRequestGameStart>':True,
                         '<CurrentGame:IsCountingDown>':False})
        s.answers=[True]
        for _ in range(2):
            s.frame()
            s.invoke(s.panel['launch'],'onRelease',[])
        assert s.log==['check','countdown_request']
        s.frame()
        assert '[FOCQA] countdown' not in s.traces
        s.states['<CurrentGame:IsCountingDown>']=True
        s.frame()
        assert '[FOCQA] countdown' in s.traces
        results['host_start']=dict(actions=s.log,events=s.traces)
        s=create()
        s.answers=[True]
        s.invoke(s.panel['join'],'onRelease',[])
        picker=s.root['fcFriendsHost']
        s.invoke(picker,'onLoadComplete',[])
        assert picker['onlineFriendsMenu_mc']['allowInvites'] is False
        live(s,[1,0])
        s.states.update({'<CurrentGame:IsHost>':False,'<CurrentGame:SelectedMapID>':s.map_ids[0]})
        s.invoke(picker,'onEnterFrame',[])
        s.frame()
        assert '[FOCQA] guest' in s.traces and not s.panel['join']['_visible']
        s.states['<CurrentGame:IsCountingDown>']=True
        s.frame()
        assert '[FOCQA] guest_countdown' in s.traces
        assert s.log==['check','friends','focus_restored']
        results['guest_picker']=dict(actions=s.log,events=s.traces)
    return dict(source='simulation',movie_sha256=movie,results=results)

def compare(installed,local=LOCAL):
    info=json.loads((local/'verified.json').read_text('utf8'))
    raw=installed.read_bytes()
    current=digest(raw)
    saved=local/'installed.json'
    previous=json.loads(saved.read_text('utf8')) if saved.is_file() else {}
    require(current in (RELEASE,info['sha256'],previous.get('sha256')),'unknown installed menu')
    baseline=raw if current==RELEASE else (local/'baseline.xxx').read_bytes()
    dev=raw if current==info['sha256'] else (local/'development.xxx').read_bytes()
    return dict(installed='0.6.6' if current==RELEASE else ('DEV' if current==info['sha256'] else 'previous DEV'),
                baseline=replay(baseline,RELEASE,MOVIE),
                development=replay(dev,info['sha256'],info['movie_sha256']))

if __name__=='__main__':
    result=compare(BASE/FRONT)
    (LOCAL/'comparison.json').write_text(json.dumps(result,indent=2),'utf8')
    print(json.dumps(result))
