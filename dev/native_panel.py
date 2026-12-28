"""Build the campaign UI from the local 0.4 movie used by Party UI 0.6.6."""
from foc_panel import *

VERSION='1.0.9 Dev'
ROSTER_NAME_WIDTH=222

def panel(m):
    return panel_actions(Asm(m,89929))


def panel_actions(a):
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
        init+=setv(slot,'onRollOver',fn(setv(r(1),'_alpha',p(25))))+setv(slot,'onRollOut',fn(setv(r(1),'_alpha',p(0))))+setv(slot,'onReleaseOutside',fn(setv(r(1),'_alpha',p(0))))
        init+=setv(slot,'onDragOut',get(slot,'onRollOut'))
        occupied=prop('countNow')+p(i)+op(103)
        init+=setv(slot,'onRelease',fn(check+iff(state(1),iff(occupied,send(p(60+i)) if i else ret,send(p(4))))))

    cand=prop('candidate')
    level=get(get(par,'_parent'),'gameDifficulty')
    code=add(p(10),cand)
    for i in range(4):code=iff(eq(level,p(i)),add(p(100+20*i),cand),code)
    selectCmd=iff(eq(cmd,p(0)),send(code)+setv(par,'candidate',p(0))+setv(par,'canPlay',p(False)))
    cancel=iff(state(1)+eq(cmd,p(0))+op(16),setv(par,'candidate',p(0))+setv(par,'canPlay',p(False))+send(p(10)))
    approve=iff(prop('metrics'),send(p(9)),iff(prop('confirmLogs')+op(52)+op(103),send(p(8))+setv(par,'confirmLogs',p(0)),setv(par,'confirmLogs',add(op(52),p(6000)))))
    # Use the stock hint-bar background, tab and press animations. Keep the
    # callbacks on the outer button so Back never receives a coop command.
    def bind(key,body):
        btn=get(clip,key)
        me=r(1)
        primary=key=='enter'
        skin=get(me,'skin')
        def paint(active,pressed=False):
            alpha=(100 if primary else 18) if active else 0
            color=0xffffff if pressed else 0xbbffff if active else 0xffd05b if primary else 0xadecf5
            effect=setv(get(me,'glow'),'_alpha',p(alpha))+setv(get(me,'caption'),'textColor',p(color))
            if not primary:
                method='pressed' if pressed else 'over' if active else 'out'
                effect+=iff(get(skin,method),call(skin,method)+op(23))
            return effect
        reset=paint(False)
        result=setv(get(btn,'glow'),'_alpha',p(0))
        if not primary:
            child=get(btn,'skin')
            result+=iff(get(child,'label_txt'),setv(get(child,'label_txt'),'_visible',p(False))+
                        setv(get(btn,'fallback'),'_visible',p(False)))
        for event,action in [('onRollOver',paint(True)),('onRollOut',reset),('onDragOut',reset),
                             ('onSetFocus',paint(True)),('onKillFocus',reset),
                             ('onReleaseOutside',reset),('onPress',paint(True,True)),('onRelease',reset+check+body)]:
            result+=setv(btn,event,fn(action))
        return result
    init+=bind('confirm',iff(state(1)+cand+p(0)+op(103)+op(16),selectCmd))
    init+=bind('cancel',cancel)+bind('logs',approve)
    init+=setv(clip,'confirmLogs',p(0))
    play=iff(prop('chapter')+p(0)+op(103)+prop('canPlay')+op(16),send(add(p(40),prop('chapter'))))
    noLobby=state(0)+state(4)+op(17)+state(8)+op(17)
    guest=iff(prop('chapter'),iff(prop('meReady'),send(p(7)),send(p(6))))
    enter=iff(noLobby,send(p(1)),iff(state(1),iff(cand+op(18),play),iff(state(2),guest,iff(state(7)+prop('pending')+op(16),send(p(3))))))
    join=iff(noLobby,send(p(2)),send(p(5)))
    init+=bind('enter',enter)+bind('join',join)
    ob=r(1)
    val=lambda k:get(ob,k)
    st=lambda i:eq(val('state'),p(i))
    label=lambda k,en,rus:text(ob,k,loc(en,rus))
    caption=lambda k,v:text(get(ob,k),'caption',v)
    def hide(k,b):return setv(get(ob,k),'_visible',p(not b))
    idle=st(0)+st(4)+op(17)+st(8)+op(17)
    joined=st(1)+st(2)+op(17)
    tick=iff(browse+op(18),setv(ob,'_visible',p(False))+ret)
    tick+=iff(st(1)+op(18),setv(ob,'candidate',p(0)))
    tick+=iff(joined+op(18),setv(ob,'confirmLogs',p(0))+setv(ob,'seenChapter',p(0)))
    def enable(k,condition):
        return setv(get(ob,k),'enabled',condition)+setv(get(ob,k),'_alpha',iff(condition,p(100),p(42)))
    ready=idle+st(1)+val('canPlay')+op(16)+val('chapter')+op(16)+op(17)+st(2)+val('chapter')+op(16)+op(17)+st(7)+val('pending')+op(16)+op(17)
    tick+=enable('enter',ready)+setv(get(ob,'status'),'textColor',p(0x8af0ff))
    tick+=hide('enter',False)+hide('confirm',True)+hide('logs',True)+hide('cancel',True)
    tick+=hide('join',True)+label('heading','SQUAD','ОТРЯД')
    tick+=text(ob,'count',iff(joined,add(val('countNow'),p(' / 4')),p('')))+text(ob,'hint',p(''))
    for i in range(4):
        j=str(i)
        occupied=joined+val('countNow')+p(i)+op(103)+op(16)
        nick=val('name'+j)
        tick+=setv(get(ob,'slot'+j),'_visible',st(1) if i else p(False))
        tick+=setv(get(ob,'who'+j),'textColor',iff(occupied,p(0xe4ffff),p(0x89b6c4)))
        tick+=setv(get(ob,'role'+j),'textColor',iff(occupied,iff(val('ready'+j),p(0x88ffff),p(0xffd05b)) if i else p(0xffd05b),p(0x67c7d7)))
        tick+=text(ob,'who'+j,iff(occupied,iff(nick,nick,p('...')),loc('OPEN SLOT','СВОБОДНО')))
        name_field=get(ob,'who'+j)
        name_width=get(name_field,'textWidth')
        # Preserve the font and the full alias. Fit horizontally only when
        # the engine reports that this particular string exceeds its field.
        available=ROSTER_NAME_WIDTH-4
        tick+=setv(name_field,'_xscale',iff(name_width+p(available)+op(103),
                                          p(available*100)+name_width+op(13),p(100)))
        ping=val('ping'+j)
        suffix=iff(ping+p(-1)+op(103),add(add(p('  '),ping),loc(' ms',' мс')),p(''))
        role=iff(val('ready'+j),loc('READY','ГОТОВ'),loc('WAITING','ЖДЁМ'))
        role=iff(eq(val('kick'),p(i)),loc('CLICK AGAIN TO KICK','ПОВТОРИТЕ ДЛЯ ИСКЛ.'),add(role,suffix))
        tick+=text(ob,'role'+j,iff(occupied,role if i else loc('HOST','ХОСТ'),iff(st(1),loc('INVITE VIA STEAM','ПРИГЛАСИТЬ В STEAM'),p(''))))
    tick+=iff(op(52)+val('last')+op(11)+p(2400)+op(103),
              enable('enter',p(False))+label('status','NO MOD RESPONSE','МОД НЕ ОТВЕЧАЕТ')+caption('enter',p('...'))+ret)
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
    tick+=iff(st(5),hide('join',True)+label('status','LOADING CHAPTER','ЗАГРУЗКА ГЛАВЫ')+caption('enter',loc('LOADING','ЗАГРУЗКА'))+ret)
    tick+=iff(joined+op(18),label('status','CONNECTING','ПОДКЛЮЧЕНИЕ')+caption('enter',p('...'))+ret)
    tick+=hide('logs',False)+caption('logs',iff(val('metrics'),loc('Stop stats','Отключить'),iff(val('confirmLogs')+op(52)+op(103),loc('I AGREE','СОГЛАСЕН'),loc('Dev Stats','Статистика'))))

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

    def difficulty(value):
        diff=p('')
        for i,pair in enumerate([('EASY','ЛЕГКО'),('NORMAL','СРЕДНЕ'),('HARD','ТЯЖЕЛО')]):
            diff=iff(eq(value,p(i)),add(p('  '),loc(*pair)),diff)
        return diff
    diff=difficulty(val('difficulty'))
    tick+=setv(get(ob,'status'),'textColor',iff(val('chapter'),p(0xffd05b),p(0x94ffff)))
    tick+=text(ob,'status',iff(val('chapter'),add(add(loc('CHAPTER ','ГЛАВА '),val('chapter')),diff),loc('SELECT CHAPTER','ВЫБОР ГЛАВЫ')))
    tick+=iff(val('confirmLogs')+op(52)+op(103),text(ob,'hint',iff(st(1),loc('Receive game stats?','Принимать статистику игры?'),loc('Send game stats to host?','Отправлять данные игры хосту?'))))
    tick+=iff(eq(val('failed'),p(-4)),hide('enter',True)+hide('logs',True)+text(ob,'hint',loc('Reopen lobby to replay','Создайте лобби заново'))+ret)
    tick+=iff(st(2)+val('confirmLogs')+op(52)+op(103)+op(18)+op(16),text(ob,'hint',iff(val('chapter'),iff(val('meReady'),loc('Waiting for host','Ждём старта от хоста'),loc('Confirm readiness','Подтвердите готовность')),loc('Host is choosing','Хост выбирает главу'))))
    tick+=iff(st(2),caption('enter',iff(val('chapter'),iff(val('meReady'),loc('UNREADY','ОТМЕНИТЬ ГОТОВНОСТЬ'),loc('READY','ГОТОВ')),loc('WAITING FOR HOST','ЖДЁМ ХОСТА')))+ret)
    tick+=setv(get(ob,'cancel'),'_visible',val('candidate')+val('chapter')+op(17))
    tick+=setv(get(ob,'cancel'),'_y',iff(val('candidate'),p(377),p(424)))+caption('cancel',loc('Cancel','Отмена'))
    tick+=setv(get(ob,'confirm'),'_visible',val('candidate')+p(0)+op(103))+caption('confirm',loc('Confirm','Подтвердить'))
    tick+=setv(get(ob,'enter'),'_visible',val('candidate')+op(18))+caption('enter',loc('PLAY','ИГРАТЬ'))
    candidate_status=add(add(loc('CHAPTER ','ГЛАВА '),val('candidate')),difficulty(get(parent,'gameDifficulty')))
    tick+=iff(val('candidate'),text(ob,'status',candidate_status)+iff(val('confirmLogs')+op(52)+op(103)+op(18),text(ob,'hint',loc('Confirm your selection','Подтвердите выбор')))+ret)
    hint=iff(val('chapter'),iff(val('canPlay'),iff(eq(val('countNow'),p(1)),loc('Solo / invite via a slot','Соло / пригласите через слот'),loc('Squad ready','Отряд готов')),loc('Waiting for readiness','Ждём готовности')),loc('Choose a chapter','Выберите главу'))
    hint=iff(val('failed')+p(0)+op(103),add(loc('Not ready: ','Не готовы: '),missing),hint)
    for reason,en,ru_text in [(-1,'Check Steam invites','Проверьте окно Steam'),(-2,'Connecting players','Подключение игроков'),(-3,'Syncing chapter','Синхронизация главы')]:
        hint=iff(eq(val('failed'),p(reason)),loc(en,ru_text),hint)
    tick+=iff(val('confirmLogs')+op(52)+op(103)+op(18),text(ob,'hint',hint))
    init+=setv(clip,'onEnterFrame',fn(tick))+call(clip,'onEnterFrame')+op(23)
    code=iff(browse,init,setv(clip,'_visible',p(False)))
    return op(136,a.bytes())+code

def native_skin(symbol,depth,x,y,width,height,source_width,source_height,name):
    mat=Bits().add(1,1).coords(round(width*65536/source_width),round(height*65536/source_height))
    mat=mat.add(0,1).coords(px(x),px(y)).data()
    return swf_tag(26,bytes([38])+short(depth)+short(symbol)+mat+name.encode()+b'\0')

def layout():
    # Resolve Back from the same package used by the stock chapter hint bar.
    # No game art is included with the mod. The host clip owns the commands.
    defs=swf_tag(71,b'../_Shared/SharedComponents.swf\0\x01\0'+short(1)+short(647)+b'mc_panelButtonSlim\0')
    cyan=0x8af0ff
    gold=0xffd05b
    pale=0xd7f8ff
    dim=0x96bac7
    bg=plate(620,314,496,[
        (rgba(0x38727e,210),polygon(0,0,314,496,18)),
        (rgba(0x020e16,248),polygon(1,1,312,494,17)),
        (rgba(0x0b3242,235),polygon(2,2,310,52,16)),
        (rgba(0x104452,175),polygon(2,2,310,25,15)),
        (rgba(cyan),polygon(0,0,124,3)),
        (rgba(0x489eae),polygon(131,0,45,2)),
        (rgba(0x326371),polygon(15,303,284,1)),
        (rgba(cyan),polygon(255,493,58,3))])
    defs+=bg
    for sid,fill,edge in [(621,0x123644,gold),(622,0x0b202e,0x497984),(638,0x137082,cyan)]:
        defs+=plate(sid,280,59,[(rgba(fill),polygon(0,0,280,59,8)),
            (rgba(edge),polygon(0,0,2,47)),(rgba(edge,85),polygon(43,10,1,39)),
            (rgba(edge,115),polygon(263,58,17,1))])
    fields=[(625,196,40,26,cyan),(626,72,29,19,pale,1),
            (627,39,33,20,gold,2),(628,39,33,19,dim,2),
            (629,ROSTER_NAME_WIDTH,27,19,pale),(630,222,22,14,gold),(631,222,22,14,dim),
            (632,252,34,20,gold,2),(633,280,26,14,pale,2),(634,280,25,16,cyan,2),
            (653,150,22,12,dim)]
    defs+=b''.join(edit(*v) for v in fields)
    # MainMenuButton uses the 229x47 bracket sprite (366) and gold/cyan text.
    defs+=plate(623,280,49,[(rgba(0x061d28,185),polygon(0,0,280,49,8))])
    defs+=sprite(635,place(623,1,0,0)+native_skin(366,2,0,0,280,49,229,47,'glow')+place(632,3,14,8,'caption'))
    for sid,width,height,size in [(639,134,30,15),(643,112,25,13),(648,134,30,15)]:
        defs+=plate(sid,width,height,[(rgba(0x0f3d4d,145),polygon(0,0,width,height))])
        defs+=plate(sid+1,width,height,[(rgba(0x237387,170),polygon(0,0,width,height))])
        defs+=edit(sid+2,width,height,size,cyan,2)
        defs+=sprite(sid+3,place(sid,1,0,0,'fallback')+
            native_skin(647,2,width//2,0,width,height,160,25,'skin')+
            place(sid+1,3,0,0,'glow')+place(sid+2,4,0,4,'caption'))
    defs+=sprite(652,place(638,1,0,0))
    body=place(620,1,0,0)+place(625,2,17,8,'heading')+place(626,3,224,13,'count')
    for i in range(4):
        y=56+62*i
        row=10+4*i
        body+=place(622 if i else 621,row,17,y)
        body+=place(628 if i else 627,row+1,19,y+15,'no'+str(i))
        body+=place(629,row+2,73,y+4,'who'+str(i))
        body+=place(631 if i else 630,row+3,73,y+31,'role'+str(i))
        body+=place(652,33+i,17,y,'slot'+str(i))
    body+=place(634,29,17,307,'status')+place(633,31,17,333,'hint')
    body+=place(635,30,17,367,'enter')+place(651,38,17,424,'join')
    body+=place(653,32,17,468,'version')
    body+=place(642,39,163,424,'cancel')+place(646,40,185,466,'logs')+place(642,41,17,377,'confirm')
    return defs+sprite(636,body)+swf_tag(56,short(1)+short(636)+b'fcRosterPanel\0')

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
    require(h(m,100448)==366 and h(m,100466)==366,'native menu focus sprite')
    result=m[:87089]+m[100361:100476]+layout()+chapter+m[100331:100361]+m[100476:110501]+badge+main+m[124492:]
    return result[:4]+w(len(result))+result[8:]

def local_movie():
    raw=(BASE/(FRONT+'.foc-preview03.previous.084d889c25b0')).read_bytes()
    require(digest(raw)==ACTIVE,'source archive')
    return bytes(unpack(raw)[5543301:5543301+389492])

if __name__=='__main__':
    new=make(local_movie())
    print(len(new),digest(new))
