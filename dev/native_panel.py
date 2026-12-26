"""Build the campaign UI from the local 0.4 movie used by Party UI 0.6.6."""
from foc_panel import *

VERSION='1.0.7 Dev'

def panel(m):
    a=Asm(m,89929)
    chapter_dispatch(a)
    p,get,setv,call=a.p,a.member,a.set,a.call
    g=a.var('_global')
    this=a.var('this')
    clip=get(this,'fcRoster')
    r=lambda i:p(reg(i))
    eq=lambda x,y:x+y+op(102)
    add=lambda x,y:x+y+op(71)
    text=lambda ob,k,v:setv(get(ob,k),'text',v)
    browse=get(g,'fcBrowse')
    ru=eq(get(g,'fcTitle'),p('КООПЕРАТИВ'))
    loc=lambda en,rus:iff(ru,p(rus),p(en))
    cmd=get(g,'fcCommand')
    send=lambda value:iff(eq(cmd,p(0)),setv(g,'fcCommand',value))
    ret=p(None)+op(62)
    # The original chapter clip and selectedIndex remain the authority for unlocks.
    select=(iff(browse+op(18),ret)+get(r(1),'_parent')+store(2)+
            get(get(r(2),'mapList_mc'),'selectedIndex')+store(4))
    unlocked=eq(get(r(2),'mapAvailabilityArr')+r(4)+op(78),p('unlocked'))
    valid=(r(4)+op(68)+p('number')+op(102)+r(4)+p(-1)+op(103)+op(16)+
           r(4)+p(13)+op(72)+op(16)+eq(r(4)+p(1)+op(63),p(0))+op(16)+unlocked+op(16))
    select+=iff(valid,setv(r(1),'candidate',add(r(4),p(1))))
    init=(setv(this,'_x',p(-188))+setv(this,'_y',p(69))+setv(this,'_xscale',p(65))+setv(this,'_yscale',p(65))+
          setv(clip,'_xscale',p(154))+setv(clip,'_yscale',p(154))+setv(clip,'_visible',p(True))+
          setv(clip,'candidate',p(0))+setv(clip,'selectChapter',fn(select))+
          setv(g,'fcCommand',p(0))+setv(g,'fcSquad',clip)+setv(clip,'last',p(-10000))+
          text(clip,'version',p('FoC Co-op  '+VERSION)))
    # Numeric GFx exchange. The game's own VM invokes this method on its game thread.
    # Parameters r2..6: state, population, confirmed chapter, pending, slot.
    # r7..22 contain one name in UTF-16. Never interpret a name as code.
    cur=get(g,'fcSquad')
    live=browse+cur+op(68)+p('movieclip')+op(102)+op(16)+get(cur,'_visible')+op(16)
    bridge=iff(live+op(18),p(0)+op(62))
    for i,k in enumerate(['state','countNow','chapter','pending'],2):
        bridge+=setv(cur,k,r(i))
    for i,k in enumerate(['meReady','metrics','kick','failed','difficulty','canPlay'],25):
        bridge+=setv(cur,k,r(i))
    for k,index in [('ready',23),('ping',24),('loaded',31)]:
        bridge+=cur+add(p(k),r(6))+r(index)+op(79)
    bridge+=setv(cur,'last',op(52))+p('')+store(23)
    for i in range(7,23):
        bridge+=iff(r(i)+p(0)+op(103),add(r(23),call(a.var('String'),'fromCharCode',r(i)))+store(23))
    bridge+=cur+add(p('name'),r(6))+r(23)+op(79)
    bridge+=cmd+store(24)+setv(g,'fcCommand',p(0))+add(p(4100),r(24))+op(62)
    header=b'\0'+short(30)+bytes([33])+short(0x29)+b''.join(bytes([i])+('v%d'%i).encode()+b'\0' for i in range(2,32))
    init+=setv(g,'fcSteam',op(142,header+short(len(bridge)))+bridge)
    # All click targets are native Scaleform clips, with their original coordinates.
    par=get(r(1),'_parent')
    def prop(k):return get(par,k)
    def state(i):return eq(prop('state'),p(i))
    fresh=op(52)+prop('last')+op(11)+p(2400)+op(72)
    check=iff((browse+fresh+op(16))+op(18),ret)
    for i in range(4):
        slot=get(clip,'slot'+str(i))
        init+=text(clip,'no'+str(i),p('0'+str(i+1)))+setv(slot,'_alpha',p(0))
        init+=setv(slot,'onRollOver',fn(setv(r(1),'_alpha',p(25))))+setv(slot,'onRollOut',fn(setv(r(1),'_alpha',p(0))))
        occupied=prop('countNow')+p(i)+op(103)
        init+=setv(slot,'onRelease',fn(check+iff(state(1),iff(occupied,send(p(60+i)) if i else ret,send(p(4))))))
    init+=setv(get(clip,'launch'),'_visible',p(False))
    cand=prop('candidate')
    level=get(get(par,'_parent'),'gameDifficulty')
    code=add(p(10),cand)
    for i in range(4):code=iff(eq(level,p(i)),add(p(100+20*i),cand),code)
    selectCmd=send(code)+setv(par,'candidate',p(0))
    cancel=iff(state(1),setv(par,'candidate',p(0))+send(p(10)))
    approve=iff(prop('metrics'),send(p(9)),iff(prop('confirmLogs')+op(52)+op(103),send(p(8))+setv(par,'confirmLogs',p(0)),setv(par,'confirmLogs',add(op(52),p(6000)))))
    for key,body in [('confirm',iff(state(1)+cand+p(0)+op(103)+op(16),selectCmd)),('cancel',cancel),('logs',approve)]:
        btn=get(clip,key)
        init+=setv(get(btn,'glow'),'_alpha',p(0))+setv(btn,'onRelease',fn(check+body))
        init+=setv(btn,'onRollOver',fn(setv(get(r(1),'glow'),'_alpha',p(80))))+setv(btn,'onRollOut',fn(setv(get(r(1),'glow'),'_alpha',p(0))))
    init+=setv(clip,'confirmLogs',p(0))
    play=iff(prop('chapter')+p(0)+op(103)+prop('canPlay')+op(16),send(add(p(40),prop('chapter'))))
    noLobby=state(0)+state(4)+op(17)+state(8)+op(17)
    guest=iff(prop('chapter'),iff(prop('meReady'),send(p(7)),send(p(6))))
    enter=iff(noLobby,send(p(1)),iff(state(1),iff(cand+op(18),play),iff(state(2),guest,iff(state(7)+prop('pending')+op(16),send(p(3))))))
    join=iff(noLobby,send(p(2)),send(p(5)))
    for k,action in [('enter',enter),('join',join)]:
        btn=get(clip,k)
        glow=lambda v:setv(get(r(1),'glow'),'_alpha',p(v))
        init+=setv(get(btn,'glow'),'_alpha',p(0))+setv(btn,'onRollOver',fn(glow(88)))+setv(btn,'onRollOut',fn(glow(0)))
        init+=setv(btn,'onRelease',fn(glow(0)+check+action))
    ob=r(1)
    val=lambda k:get(ob,k)
    st=lambda i:eq(val('state'),p(i))
    label=lambda k,en,rus:text(ob,k,loc(en,rus))
    caption=lambda k,v:text(get(ob,k),'caption',v)
    def hide(k,b):return setv(get(ob,k),'_visible',p(not b))
    idle=st(0)+st(4)+op(17)+st(8)+op(17)
    joined=st(1)+st(2)+op(17)
    tick=iff(browse+op(18),setv(ob,'_visible',p(False))+ret)
    tick+=iff(st(2)+st(7)+op(17),setv(ob,'candidate',p(0)))
    tick+=hide('enter',False)+hide('confirm',True)+hide('logs',True)+hide('cancel',True)
    tick+=hide('join',True)+hide('launch',True)+label('heading','SQUAD','ОТРЯД')
    tick+=text(ob,'count',p(''))+text(ob,'hint',p(''))
    for i in range(4):
        j=str(i)
        occupied=joined+val('countNow')+p(i)+op(103)+op(16)
        nick=val('name'+j)
        tick+=text(ob,'who'+j,iff(occupied,iff(nick,nick,p('...')),loc('OPEN SLOT','СВОБОДНО')))
        ping=val('ping'+j)
        suffix=iff(ping+p(-1)+op(103),add(add(p('  '),ping),loc(' ms',' мс')),p(''))
        role=iff(val('ready'+j),loc('READY','ГОТОВ'),loc('WAITING','ЖДЁМ'))
        role=iff(eq(val('kick'),p(i)),loc('KICK? CLICK AGAIN','ИСКЛЮЧИТЬ? ЕЩЁ РАЗ'),add(role,suffix))
        tick+=text(ob,'role'+j,iff(occupied,role if i else loc('HOST','ХОСТ'),iff(st(1),loc('INVITE VIA STEAM','ПРИГЛАСИТЬ В STEAM'),p(''))))
    tick+=iff(op(52)+val('last')+op(11)+p(2400)+op(103),
              label('status','NO MOD RESPONSE','МОД НЕ ОТВЕЧАЕТ')+caption('enter',p('...'))+ret)
    tick+=hide('join',False)+caption('join',iff(idle,loc('JOIN FRIEND','К ДРУГУ'),loc('LEAVE LOBBY','ВЫЙТИ ИЗ ЛОББИ')))
    missing=p('')
    for mask in range(2,16,2):
        nums=' '.join(str(i+1) for i in range(1,4) if mask&(1<<i))
        missing=iff(eq(val('failed'),p(mask)),p(nums),missing)
    tick+=iff(st(8),label('status','TIMEOUT 60s','ТАЙМАУТ 60 с')+text(ob,'hint',add(loc('Not loaded: ','Не загрузились: '),missing))+caption('enter',loc('RETRY','ПОВТОРИТЬ'))+ret)
    tick+=iff(idle,caption('enter',loc('CREATE LOBBY','СОЗДАТЬ ЛОББИ'))+
              text(ob,'status',iff(st(4),loc('CHECK STEAM','ПРОВЕРЬТЕ STEAM'),loc('PRIVATE GAME','ЗАКРЫТАЯ ИГРА')))+ret)
    tick+=iff(st(7),label('status','STEAM INVITE','ПРИГЛАШЕНИЕ STEAM')+
              caption('enter',iff(val('pending'),loc('ACCEPT','ПРИНЯТЬ'),loc('WAITING','ОЖИДАНИЕ')))+ret)
    tick+=iff(joined+op(18),label('status','CONNECTING','ПОДКЛЮЧЕНИЕ')+caption('enter',p('...'))+ret)
    tick+=hide('logs',False)+caption('logs',iff(val('metrics'),loc('Stop stats','Отключить'),iff(val('confirmLogs')+op(52)+op(103),loc('I AGREE','СОГЛАСЕН'),loc('Dev Stats','Статистика'))))
    tick+=caption('join',add(add(loc('LEAVE  ','ВЫЙТИ  '),val('countNow')),p(' / 4')))
    # Use the stock chapter clip, including its localized heading and preview.
    # An acknowledged selection is highlighted once, never overwrite a later hover.
    chapterIndex=val('chapter')+p(1)+op(11)
    parent=get(ob,'_parent')
    changed=eq(val('seenChapter'),val('chapter'))+op(18)
    item=get(parent,'DLC_Data')+chapterIndex+op(78)
    update=(setv(get(parent,'mapList_mc'),'selectedIndex',chapterIndex)+
            call(get(parent,'chapterInfo'),'updateMenuSelection',chapterIndex)+op(23)+
            call(get(parent,'chapterInfo'),'updatePanelInfo',chapterIndex)+op(23))
    tick+=iff(changed,iff(val('chapter')+p(0)+op(103)+val('chapter')+p(14)+op(72)+op(16),
              iff(item,update+setv(ob,'seenChapter',val('chapter'))),setv(ob,'seenChapter',p(0))))

    diff=p('')
    for i,pair in enumerate([('EASY','ЛЕГКО'),('NORMAL','СРЕДНЕ'),('HARD','ТЯЖЕЛО')]):
        diff=iff(eq(val('difficulty'),p(i)),add(p('  '),loc(*pair)),diff)
    tick+=setv(get(ob,'status'),'textColor',iff(val('chapter'),p(0xffd05b),p(0x94ffff)))
    tick+=text(ob,'status',iff(val('chapter'),add(add(loc('CHAPTER ','ГЛАВА '),val('chapter')),diff),loc('SELECT CHAPTER','ВЫБОР ГЛАВЫ')))
    tick+=iff(val('confirmLogs')+op(52)+op(103),text(ob,'hint',iff(st(1),loc('Receive game stats?','Принимать статистику игры?'),loc('Send game stats to host?','Отправлять данные игры хосту?'))))
    tick+=iff(st(2),caption('enter',iff(val('chapter'),iff(val('meReady'),loc('NOT READY','НЕ ГОТОВ'),loc('READY','ГОТОВ')),loc('WAITING FOR HOST','ЖДЁМ ХОСТА')))+ret)
    tick+=setv(get(ob,'cancel'),'_visible',val('candidate')+val('chapter')+op(17))+caption('cancel',loc('Cancel','Отмена'))
    tick+=setv(get(ob,'confirm'),'_visible',val('candidate')+p(0)+op(103))+caption('confirm',loc('Confirm','Подтвердить'))
    tick+=setv(get(ob,'enter'),'_visible',val('candidate')+op(18))+caption('enter',loc('PLAY','ИГРАТЬ'))
    tick+=iff(val('candidate'),text(ob,'status',add(loc('CHAPTER ','ГЛАВА '),val('candidate')))+text(ob,'hint',loc('Confirm below','Подтвердите выбор внизу'))+ret)
    tick+=iff(val('confirmLogs')+op(52)+op(103)+op(18),text(ob,'hint',iff(val('chapter'),iff(val('canPlay'),loc('Chapter locked in','Выбор подтверждён'),loc('Waiting for readiness','Ждём готовности')),loc('Choose a chapter','Выберите главу'))))
    init+=setv(clip,'onEnterFrame',fn(tick))+call(clip,'onEnterFrame')+op(23)
    code=iff(browse,init,setv(clip,'_visible',p(False)))
    return op(136,a.bytes())+code

def layout():
    # Flat controls below the map, sized to match Back in chapter coordinates.
    def small(sid,width,height,size):
        normal=plate(sid,width,height,[(rgba(0x0d2933),polygon(0,0,width,height))])
        hover=plate(sid+1,width,height,[(rgba(0x226578),polygon(0,0,width,height))])
        return normal+hover+edit(sid+2,width,height,size,0x94ffff,2)+sprite(sid+3,place(sid,1,0,0)+place(sid+1,2,0,0,'glow')+place(sid+2,3,0,4,'caption'))
    base=small(639,110,25,13)+small(643,90,23,12)+geometry()
    # Append native button instances before the roster sprite's ShowFrame/End.
    pos=0
    while pos<len(base):
        k=h(base,pos)
        n=u(base,pos+2) if k%64==63 else k%64
        start=pos+(6 if k%64==63 else 2)
        end=start+n
        if k>>6==39 and h(base,start)==636:
            require(base[end-4:end]==STOP,'roster frame')
            more=place(642,39,-177,436,'cancel')+place(646,40,207,503,'logs')+place(642,41,-297,436,'confirm')
            return base[:pos]+swf_tag(39,base[start:end-4]+more+STOP)+base[end:]
        pos=end
    raise ValueError('roster not found')

def make(m):
    require(digest(m)==MOVIE4,'source movie')
    pc=panel(m)
    split=3+h(pc,1)
    action=pc[:split]+chapter_actions(m)+pc[split:]+m[100311:100313]
    chapter=swf_tag(39,m[87095:89923]+place(636,175,563,-183,'fcRoster')+swf_tag(12,action)+STOP)
    # Keep the original Co-op entry and its transition into the stock chapter selector.
    # Disable legacy fcPick / openCoop paths into Multiplayer Party Lobby.
    a=Asm(m,110517)
    ret=a.p(None)+op(62)
    start=110520+h(m,110518)
    main=op(136,a.bytes())+m[start:116917]+short(len(ret))+ret+m[117019:119195]+short(len(ret))+ret+m[119305:120596]
    badge=edit(637,228,26,15,0x98ecfa).replace(bytes([13,49])+short(93),bytes([141,49])+short(93))
    badge=swf_tag(37,badge[6:]+('FoC Co-op  '+VERSION).encode()+b'\0')
    main=swf_tag(39,m[110507:110511]+swf_tag(12,main)+m[120596:124488]+place(637,36,-595,104,'fcBuild')+m[124488:124492])
    result=m[:87089]+layout()+chapter+m[100331:110501]+badge+main+m[124492:]
    return result[:4]+w(len(result))+result[8:]

def local_movie():
    raw=(BASE/(FRONT+'.foc-preview03.previous.084d889c25b0')).read_bytes()
    require(digest(raw)==ACTIVE,'source archive')
    return bytes(unpack(raw)[5543301:5543301+389492])

if __name__=='__main__':
    new=make(local_movie())
    print(len(new),digest(new))
else:
    new=make(local_movie())
