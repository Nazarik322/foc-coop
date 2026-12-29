"""Compile only the Co-op panel. No game installation or menu files are read."""
from struct import pack
from avm1 import (Asm, Bits, chapter_dispatch, edit, fn, h, iff, op, place, plate,
                  polygon, px, reg, rgba, short, sprite, store, swf_tag)
from project import VERSION

ROSTER_NAME_WIDTH=222
PANEL_WIDTH=314
BUTTON_WIDTH=134
SECONDARY_CENTER=(PANEL_WIDTH-BUTTON_WIDTH)//2
TEXT_GUTTER=4
AMBER=0xffd05b
FOCUS=0xbbffff
SECONDARY=0xadecf5
DISABLED=0xaac6ce

def panel_actions(a):
    chapter_dispatch(a)
    p,get,setv,call=a.p,a.member,a.set,a.call
    g=a.var('_global')
    this=a.var('this')
    clip=get(this,'fcRoster')
    r=lambda i:p(reg(i))
    eq=lambda x,y:x+y+op(102)
    add=lambda x,y:x+y+op(71)
    def text(ob,k,value):
        # A text assignment invalidates Scaleform's layout even when the
        # string has not changed. r13 is local to the frame callback.
        field=get(ob,k)
        return value+store(13)+iff(eq(get(field,'text'),r(13))+op(18),setv(field,'text',r(13)))
    browse=get(g,'fcBrowse')
    ru=eq(get(g,'fcTitle'),p('КООПЕРАТИВ'))
    loc=lambda en,rus:iff(ru,p(rus),p(en))
    cmd=get(g,'fcCommand')
    send=lambda value:iff(eq(cmd,p(0)),setv(g,'fcCommand',value))
    ret=p(None)+op(62)
    # The original chapter clip and selectedIndex remain the authority for unlocks.
    select=(iff(browse+eq(get(r(1),'state'),p(1))+op(16)+op(18),ret)+
            setv(r(1),'dirty',p(True))+setv(r(1),'candidate',p(0))+get(r(1),'_parent')+store(2)+
            get(get(r(2),'mapList_mc'),'selectedIndex')+store(4))
    unlocked=eq(get(r(2),'mapAvailabilityArr')+r(4)+op(78),p('unlocked'))
    valid=(r(4)+op(68)+p('number')+op(102)+r(4)+p(-1)+op(103)+op(16)+
           r(4)+p(13)+op(72)+op(16)+eq(r(4)+p(1)+op(63),p(0))+op(16)+unlocked+op(16))
    select+=iff(valid,setv(r(1),'candidate',add(r(4),p(1))))
    init=(setv(this,'_x',p(-188))+setv(this,'_y',p(69))+setv(this,'_xscale',p(65))+setv(this,'_yscale',p(65))+
          setv(clip,'_xscale',p(154))+setv(clip,'_yscale',p(154))+setv(clip,'_visible',p(True))+
          setv(clip,'dirty',p(True))+setv(clip,'candidate',p(0))+setv(clip,'selectChapter',fn(select))+
          setv(g,'fcCommand',p(0))+setv(g,'fcSquad',clip)+setv(clip,'last',p(-10000))+
          setv(get(clip,'version'),'text',p('FoC Co-op  '+VERSION)))
    # Numeric GFx exchange. The game's own VM invokes this method on its game thread.
    # Parameters r2..6: state, population, confirmed chapter, pending, slot.
    # r7..22 contain one name in UTF-16. Never interpret a name as code.
    cur=get(g,'fcSquad')
    live=browse+cur+op(68)+p('movieclip')+op(102)+op(16)+get(cur,'_visible')+op(16)
    bridge=iff(live+op(18),p(0)+op(62))
    def responsive(panel):
        return op(52)+get(panel,'last')+op(11)+p(2400)+op(72)

    def clear_slots(first):
        return b''.join(setv(cur,key+str(i),p(value)) for i in range(first,4)
                        for key,value in [('name',''),('ready',0),('ping',-1),('loaded',0)])

    # One member is refreshed per poll. A slot may be reassigned before
    # its name arrives. Never display the old player's name, vote or ping.
    changed_role=eq(r(2),get(cur,'state'))+op(18)
    loading=eq(r(2),p(5))+eq(get(cur,'state'),p(1))+op(16)
    reset=responsive(cur)+op(18)+changed_role+loading+op(18)+op(16)+op(17)
    dirty=setv(cur,'dirty',p(True))
    bridge+=iff(reset,dirty+clear_slots(0)+setv(cur,'confirmLogs',p(0))+setv(cur,'candidate',p(0)),
                iff(r(3)+get(cur,'countNow')+op(72),clear_slots(1)))
    bridge+=iff(eq(r(26),get(cur,'metrics'))+op(18),setv(cur,'confirmLogs',p(0)))
    def update_value(key,value):
        return iff(eq(cur+key+op(78),value)+op(18),dirty+cur+key+value+op(79))
    for i,k in enumerate(['state','countNow','chapter','pending'],2):
        bridge+=update_value(p(k),r(i))
    for i,k in enumerate(['meReady','metrics','kick','failed','difficulty','canPlay'],25):
        bridge+=update_value(p(k),r(i))
    for k,index in [('ready',23),('ping',24),('loaded',31)]:
        bridge+=update_value(add(p(k),r(6)),r(index))
    bridge+=setv(cur,'last',op(52))+p('')+store(23)
    for i in range(7,23):
        bridge+=iff(r(i)+p(0)+op(103),add(r(23),call(a.var('String'),'fromCharCode',r(i)))+store(23))
    bridge+=update_value(add(p('name'),r(6)),r(23))
    bridge+=update_value(p('inviter'),iff(eq(r(2),p(7)),r(23),p('')))
    bridge+=cmd+store(24)+setv(g,'fcCommand',p(0))+add(p(4100),r(24))+op(62)
    header=b'\0'+short(30)+bytes([33])+short(0x29)+b''.join(bytes([i])+('v%d'%i).encode()+b'\0' for i in range(2,32))
    init+=setv(g,'fcSteam',op(142,header+short(len(bridge)))+bridge)
    setup,init=init,b''
    # All click targets are native Scaleform clips, with their original coordinates.
    par=get(r(1),'_parent')
    def prop(k):return get(par,k)
    def state(i):return eq(prop('state'),p(i))
    fresh=responsive(par)
    check=iff((browse+fresh+op(16)+get(r(1),'_visible')+op(16)+get(r(1),'enabled')+op(16))+op(18),ret)
    # Share handlers between buttons. Pointer and keyboard focus are
    # independent. Leaving one input mode must not erase the other.
    me=r(1)
    active=get(me,'hot')+get(me,'focused')+op(17)
    repaint=call(me,'fcPaint')+op(23)
    def flag(name,value):
        return setv(me,name,p(value))
    reset_pointer=flag('hot',False)+flag('down',False)
    focus_events={
        'onRollOver':flag('hot',True),
        'onRollOut':reset_pointer,
        'onDragOut':reset_pointer,
        'onDragOver':flag('hot',True)+flag('down',True),
        'onReleaseOutside':reset_pointer,
        'onSetFocus':flag('focused',True),
        'onKillFocus':flag('focused',False)+flag('down',False),
        'onPress':flag('down',True),
    }
    for event,action in focus_events.items():
        init+=setv(clip,'fc'+event,fn(action+repaint))

    def callbacks(btn,paint,release):
        data=setv(btn,'enabled',p(True))+setv(btn,'fcPaint',fn(paint))
        for event in focus_events:
            data+=setv(btn,event,get(clip,'fc'+event))
        return data+setv(btn,'onRelease',fn(flag('down',False)+repaint+check+setv(par,'dirty',p(True))+release))

    for i in range(4):
        slot=get(clip,'slot'+str(i))
        init+=setv(get(clip,'no'+str(i)),'text',p('0'+str(i+1)))+setv(slot,'_alpha',p(0))
        occupied=prop('countNow')+p(i)+op(103)
        paint=setv(me,'_alpha',iff(get(me,'down'),p(27),iff(active,p(17),p(0))))
        init+=callbacks(slot,paint,iff(state(1),iff(occupied,send(p(60+i)) if i else ret,send(p(4)))))

    cand=prop('candidate')
    level=get(get(par,'_parent'),'gameDifficulty')
    code=add(p(10),cand)
    for i in range(4):code=iff(eq(level,p(i)),add(p(100+20*i),cand),code)
    screen=get(par,'_parent')
    index=cand+p(1)+op(11)
    matches=eq(get(get(screen,'mapList_mc'),'selectedIndex'),index)
    available=eq(get(screen,'mapAvailabilityArr')+index+op(78),p('unlocked'))
    selectCmd=iff(eq(cmd,p(0)),iff(matches+available+op(16),send(code)+setv(par,'canPlay',p(False)))+
                  setv(par,'candidate',p(0)))
    cancel=iff(state(1)+eq(cmd,p(0))+op(16),setv(par,'candidate',p(0))+setv(par,'canPlay',p(False))+send(p(10)))
    reset_consent=setv(par,'confirmLogs',p(0))
    approve=iff(prop('metrics'),send(p(9))+reset_consent,iff(prop('confirmLogs')+op(52)+op(103),
                send(p(8))+reset_consent,setv(par,'confirmLogs',add(op(52),p(6000)))))
    # Use the stock hint-bar background, tab and press animations. Keep the
    # callbacks on the outer button so Back never receives a coop command.
    def bind(key,body):
        btn=get(clip,key)
        primary=key=='enter'
        skin=get(me,'skin')
        down=get(me,'down')
        highlighted=active+down+op(17)
        color=iff(down,p(0xffffff),iff(active,p(FOCUS),p(AMBER if primary else SECONDARY)))
        paint=setv(get(me,'glow'),'_alpha',iff(highlighted+get(me,'enabled')+op(16),p(100 if primary else 22),p(0)))
        paint+=setv(get(me,'caption'),'textColor',iff(get(me,'enabled'),color,p(DISABLED)))
        result=setv(get(btn,'glow'),'_alpha',p(0))
        if not primary:
            animate=lambda key:iff(get(skin,key),call(skin,key)+op(23))
            paint+=iff(down,animate('pressed'),iff(active,animate('over'),animate('out')))
            child=get(btn,'skin')
            result+=iff(get(child,'label_txt'),setv(get(child,'label_txt'),'_visible',p(False))+
                        setv(get(btn,'fallback'),'_visible',p(False)))
        return result+callbacks(btn,paint,body)
    init+=bind('confirm',iff(state(1)+cand+p(0)+op(103)+op(16),selectCmd))
    init+=bind('cancel',cancel)+bind('logs',approve)
    init+=setv(clip,'confirmLogs',p(0))
    play=iff(prop('chapter')+p(0)+op(103)+prop('canPlay')+op(16),send(add(p(40),prop('chapter'))))
    noLobby=state(0)+state(4)+op(17)+state(8)+op(17)
    guest=iff(prop('chapter'),iff(prop('meReady'),send(p(7)),send(p(6))))
    enter=iff(noLobby,send(p(1)),iff(state(1),iff(cand+op(18),play),iff(state(2),guest,iff(state(7)+prop('pending')+op(16),send(p(3))))))
    join=iff(noLobby,send(p(2)),send(p(5)))
    init+=bind('enter',enter)+bind('join',join)
    controls,init=init,b''
    ob=r(1)
    val=lambda k:get(ob,k)
    st=lambda i:eq(val('state'),p(i))
    label=lambda k,en,rus:text(ob,k,loc(en,rus))
    caption=lambda k,v:text(get(ob,k),'caption',v)
    def hide(k,b):return setv(get(ob,k),'_visible',p(not b))
    idle=st(0)+st(4)+op(17)+st(8)+op(17)
    joined=st(1)+st(2)+op(17)
    roster=joined+st(5)+op(17)+responsive(ob)+op(16)
    open_slots=st(1)+val('countNow')+p(0)+op(103)+op(16)+responsive(ob)+op(16)+eq(val('failed'),p(-4))+op(18)+op(16)
    tick=iff(val('confirmLogs')+op(52)+op(103)+op(18),setv(ob,'confirmLogs',p(0)))
    tick+=iff(st(1)+op(18),setv(ob,'candidate',p(0)))
    tick+=iff(joined+op(18),setv(ob,'confirmLogs',p(0))+setv(ob,'seenChapter',p(0)))
    def enable(k,condition):
        btn=get(ob,k)
        change=setv(btn,'enabled',r(11))+setv(btn,'_alpha',iff(r(11),p(100),p(65)))
        change+=setv(btn,'hot',p(False))+setv(btn,'down',p(False))+setv(btn,'focused',p(False))
        return condition+store(11)+iff(eq(get(btn,'enabled'),r(11))+op(18),change+call(btn,'fcPaint')+op(23))
    guest_slot=val('countNow')+p(1)+op(103)
    ready=(idle+st(1)+val('canPlay')+op(16)+val('chapter')+op(16)+op(17)+
           st(2)+guest_slot+op(16)+val('chapter')+op(16)+op(17)+st(7)+val('pending')+op(16)+op(17))
    tick+=enable('enter',ready+responsive(ob)+op(16))+setv(get(ob,'status'),'textColor',p(0x8af0ff))
    tick+=hide('enter',False)+hide('confirm',True)+hide('logs',True)+hide('cancel',True)
    tick+=hide('join',True)+label('heading','SQUAD','ОТРЯД')
    tick+=text(ob,'count',iff(roster,add(val('countNow'),p(' / 4')),p('')))
    tick+=setv(get(ob,'join'),'_x',p(SECONDARY_CENTER))
    for i in range(4):
        j=str(i)
        occupied=roster+val('countNow')+p(i)+op(103)+op(16)
        nick=val('name'+j)
        slot=get(ob,'slot'+j)
        tick+=setv(slot,'_visible',open_slots if i else p(False))
        tick+=setv(slot,'enabled',get(slot,'_visible'))
        tick+=iff(get(slot,'enabled')+op(18),setv(slot,'_alpha',p(0))+setv(slot,'hot',p(False))+
                  setv(slot,'down',p(False))+setv(slot,'focused',p(False)))
        tick+=setv(get(ob,'who'+j),'textColor',iff(occupied,p(0xe4ffff),p(0x89b6c4)))
        kicking=eq(val('kick'),p(i))+open_slots+op(16)
        accent=iff(kicking,p(0xff9d64),iff(val('ready'+j),p(0x88ffff),p(AMBER)))
        tick+=setv(get(ob,'role'+j),'textColor',iff(occupied,accent if i else p(AMBER),p(0x86d4df)))
        tick+=text(ob,'who'+j,iff(occupied,iff(nick,nick,p('...')),loc('OPEN SLOT','СВОБОДНО')))
        name_field=get(ob,'who'+j)
        tick+=setv(name_field,'_y',iff(occupied+open_slots+op(17),p(60+62*i),p(72+62*i)))
        ping=val('ping'+j)
        suffix=iff(ping+p(-1)+op(103),add(add(p('  '),ping),loc(' ms',' мс')),p(''))
        role=iff(val('ready'+j),loc('READY','ГОТОВ'),loc('WAITING','ЖДЁМ'))
        role=iff(kicking,loc('KICK PLAYER?','ИСКЛЮЧИТЬ ИГРОКА?'),add(role,suffix))
        role=iff(st(5),iff(val('loaded'+j),loc('LOADED','ЗАГРУЖЕНО'),loc('LOADING','ЗАГРУЗКА')),role)
        tick+=text(ob,'role'+j,iff(occupied,role if i else loc('HOST','ХОСТ'),iff(open_slots,loc('INVITE VIA STEAM','ПРИГЛАСИТЬ В STEAM'),p(''))))
    tick+=iff(responsive(ob)+op(18),setv(ob,'confirmLogs',p(0))+setv(ob,'candidate',p(0))+
              text(ob,'hint',p(''))+label('status','NO MOD RESPONSE','МОД НЕ ОТВЕЧАЕТ')+caption('enter',p('...'))+ret)
    tick+=iff(joined+op(18),text(ob,'hint',p('')))
    tick+=hide('join',False)+caption('join',iff(idle,loc('JOIN FRIEND','К ДРУГУ'),loc('Leave lobby','Выйти из лобби')))
    missing=p('')
    for mask in range(2,16,2):
        nums=' '.join(str(i+1) for i in range(1,4) if mask&(1<<i))
        missing=iff(eq(val('failed'),p(mask)),p(nums),missing)
    tick+=iff(st(8),label('status','TIMEOUT 60s','ТАЙМАУТ 60 с')+
              text(ob,'hint',iff(missing,add(loc('Not loaded: ','Не загрузились: '),missing),
                                loc('Could not start the chapter','Не удалось начать главу')))+
              caption('enter',loc('RETRY','ПОВТОРИТЬ'))+ret)
    tick+=iff(idle,caption('enter',loc('CREATE LOBBY','СОЗДАТЬ ЛОББИ'))+
              text(ob,'status',iff(st(4),loc('CHECK STEAM','ПРОВЕРЬТЕ STEAM'),loc('PRIVATE GAME','ЗАКРЫТАЯ ИГРА')))+ret)
    tick+=iff(st(7),label('status','STEAM INVITE','ПРИГЛАШЕНИЕ STEAM')+
              iff(val('pending')+val('inviter')+op(16),text(ob,'hint',add(loc('From ','От '),val('inviter'))))+
              caption('enter',iff(val('pending'),loc('ACCEPT','ПРИНЯТЬ'),loc('WAITING','ОЖИДАНИЕ')))+ret)
    tick+=iff(st(5),hide('join',True)+label('status','LOADING CHAPTER','ЗАГРУЗКА ГЛАВЫ')+caption('enter',loc('LOADING','ЗАГРУЗКА'))+ret)
    tick+=iff(st(3)+eq(val('failed'),p(-5))+op(16),hide('join',True))
    tick+=iff(st(2)+guest_slot+op(18)+op(16),label('status','CONNECTING','ПОДКЛЮЧЕНИЕ')+
              text(ob,'hint',p(''))+caption('enter',loc('WAITING','ОЖИДАНИЕ'))+ret)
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
    tick+=iff(changed+val('candidate')+op(18)+op(16),iff(val('chapter')+p(0)+op(103)+val('chapter')+p(14)+op(72)+op(16),
              iff(item,update+setv(ob,'seenChapter',val('chapter'))),setv(ob,'seenChapter',p(0))))

    def difficulty(value):
        diff=p('')
        for i,pair in enumerate([('EASY','ЛЕГКО'),('NORMAL','СРЕДНЕ'),('HARD','ТЯЖЕЛО'),('DIFFICULTY 3','СЛОЖНОСТЬ 3')]):
            diff=iff(eq(value,p(i)),add(p('  '),loc(*pair)),diff)
        return diff
    diff=difficulty(val('difficulty'))
    tick+=setv(get(ob,'status'),'textColor',iff(val('chapter'),p(0xffd05b),p(0x94ffff)))
    tick+=text(ob,'status',iff(val('chapter'),add(add(loc('CHAPTER ','ГЛАВА '),val('chapter')),diff),loc('SELECT CHAPTER','ВЫБОР ГЛАВЫ')))
    tick+=iff(val('confirmLogs')+op(52)+op(103),text(ob,'hint',iff(st(1),loc('Receive game stats?','Принимать статистику игры?'),loc('Send game stats to host?','Отправлять данные игры хосту?'))))
    tick+=iff(eq(val('failed'),p(-4)),hide('enter',True)+hide('logs',True)+text(ob,'hint',loc('Reopen lobby to replay','Создайте лобби заново'))+ret)
    tick+=iff(st(2)+val('confirmLogs')+op(52)+op(103)+op(18)+op(16),text(ob,'hint',iff(val('chapter'),iff(val('meReady'),loc('Waiting for host','Ждём старта от хоста'),loc('Confirm readiness','Подтвердите готовность')),loc('Host is choosing','Хост выбирает главу'))))
    tick+=iff(st(2),caption('enter',iff(val('chapter'),iff(val('meReady'),loc('UNREADY','НЕ ГОТОВ'),loc('READY','ГОТОВ')),loc('WAITING FOR HOST','ЖДЁМ ХОСТА')))+ret)
    tick+=setv(get(ob,'cancel'),'_visible',val('candidate')+val('chapter')+op(17))
    tick+=setv(get(ob,'cancel'),'_y',iff(val('candidate'),p(377),p(424)))+caption('cancel',loc('Cancel','Отмена'))
    tick+=iff(val('chapter')+val('candidate')+op(18)+op(16),setv(get(ob,'join'),'_x',p(17)))
    tick+=setv(get(ob,'confirm'),'_visible',val('candidate')+p(0)+op(103))+caption('confirm',loc('Confirm','Подтвердить'))
    tick+=setv(get(ob,'enter'),'_visible',val('candidate')+op(18))+caption('enter',loc('PLAY','ИГРАТЬ'))
    candidate_status=add(add(loc('CHAPTER ','ГЛАВА '),val('candidate')),difficulty(get(parent,'gameDifficulty')))
    tick+=iff(val('candidate'),text(ob,'status',candidate_status)+iff(val('confirmLogs')+op(52)+op(103)+op(18),text(ob,'hint',loc('Confirm your selection','Подтвердите выбор')))+ret)
    hint=iff(val('chapter'),iff(val('canPlay'),iff(eq(val('countNow'),p(1)),loc('Solo / invite via a slot','Соло / пригласите через слот'),loc('Squad ready','Отряд готов')),loc('Waiting for readiness','Ждём готовности')),loc('Choose a chapter','Выберите главу'))
    hint=iff(val('failed')+p(0)+op(103),add(loc('Not ready: ','Не готовы: '),missing),hint)
    for reason,en,ru_text in [(-1,'Check Steam invites','Проверьте окно Steam'),(-2,'Connecting players','Подключение игроков'),(-3,'Syncing chapter','Синхронизация главы')]:
        hint=iff(eq(val('failed'),p(reason)),loc(en,ru_text),hint)
    hint=iff(val('kick'),loc('Click the slot again to kick','Ещё раз по слоту для исключения'),hint)
    tick+=iff(val('confirmLogs')+op(52)+op(103)+op(18),text(ob,'hint',hint))
    # Keep text centered after fitting. Scale only measured overflows and
    # always return to full size when a shorter label replaces a long one.
    def fit(field,width,left=None):
        available=width-TEXT_GUTTER
        measure=get(field,'textWidth')
        overflow=measure+p(available)+op(103)
        compact=setv(field,'_xscale',p(available*100)+measure+op(13))
        restore=setv(field,'_xscale',p(100))
        if left is not None:
            shift=p(width)+p(width*available)+measure+op(13)+op(11)+p(2)+op(13)
            compact+=setv(field,'_x',add(p(left),shift))
            restore+=setv(field,'_x',p(left))
        return iff(overflow,compact,iff(eq(get(field,'_xscale'),p(100))+op(18),restore))
    # Native polls signal real changes. Handle local input, loss of contact,
    # consent expiry and difficulty immediately, even between those polls.
    # A slow refresh also picks up chapter data or a skin loaded asynchronously.
    changed_level=eq(get(parent,'gameDifficulty'),val('lastDifficulty'))+op(18)
    expired=val('confirmLogs')+op(52)+op(103)+op(18)+val('confirmLogs')+op(16)
    refresh=(val('dirty')+eq(responsive(ob),val('wasLive'))+op(18)+op(17)+
             changed_level+op(17)+expired+op(17)+op(52)+val('painted')+op(11)+p(499)+op(103)+op(17))
    update=(setv(ob,'dirty',p(False))+setv(ob,'wasLive',responsive(ob))+
            setv(ob,'lastDifficulty',get(parent,'gameDifficulty'))+setv(ob,'painted',op(52))+
            call(ob,'fcUpdate')+op(23))
    for key in ('enter','confirm','cancel','join','logs'):
        btn=get(ob,key)
        captured=get(btn,'hot')+get(btn,'focused')+op(17)+get(btn,'down')+op(17)
        clear=b''.join(setv(btn,flag_name,p(False)) for flag_name in ('hot','focused','down'))
        update+=iff(get(btn,'_visible')+op(18)+captured+op(16),clear+call(btn,'fcPaint')+op(23))
        if key!='enter':
            label_field=get(get(btn,'skin'),'label_txt')
            update+=iff(label_field+get(label_field,'_visible')+op(16),setv(label_field,'_visible',p(False))+
                        setv(get(btn,'fallback'),'_visible',p(False)))
    frame=iff(browse+op(18),setv(ob,'_visible',p(False))+ret)+iff(refresh,update)
    for i in range(4):
        frame+=fit(get(ob,'who'+str(i)),ROSTER_NAME_WIDTH)
    for name in ('status','hint'):
        frame+=fit(get(ob,name),280,17)
    for key,width,left in [('enter',252,14),('confirm',134,0),('cancel',134,0),('join',134,0),('logs',112,0)]:
        button=get(ob,key)
        frame+=iff(get(button,'_visible'),fit(get(button,'caption'),width,left))
    init+=setv(clip,'fcUpdate',fn(tick))+setv(clip,'onEnterFrame',fn(frame))+call(clip,'onEnterFrame')+op(23)
    # Keep each branch below the signed 16-bit AVM1 jump limit.
    code=iff(browse,setup,setv(clip,'_visible',p(False)))+iff(browse,controls)+iff(browse,init)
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
    dim=0xaacbd4
    bg=plate(620,314,496,[
        (rgba(0x38727e,210),polygon(0,0,314,496,18)),
        (rgba(0x020e16,248),polygon(1,1,312,494,17)),
        (rgba(0x0b3242,235),polygon(2,2,310,52,16)),
        (rgba(0x104452,175),polygon(2,2,310,25,15)),
        (rgba(0x052231,226),polygon(214,9,83,34,7)),
        (rgba(0x38727e),polygon(214,9,2,25)),
        (rgba(0x63d6ec),polygon(221,41,23,2)),
        (rgba(cyan),polygon(0,0,124,3)),
        (rgba(0x489eae),polygon(131,0,45,2)),
        (rgba(0x326371),polygon(17,303,280,1)),
        (rgba(0x326371),polygon(17,460,280,1)),
        (rgba(0x489eae),polygon(17,460,33,1)),
        (rgba(cyan),polygon(255,493,58,3))])
    defs+=bg
    for sid,fill,edge in [(621,0x123644,gold),(622,0x0b202e,0x497984),(638,0x137082,cyan)]:
        defs+=plate(sid,280,59,[(rgba(fill),polygon(0,0,280,59,8)),
            (rgba(0x03141e,135),polygon(3,3,39,53,6)),
            (rgba(edge),polygon(0,0,3,48)),(rgba(edge,92),polygon(43,10,1,39)),
            (rgba(edge,80),polygon(252,0,20,1)),
            (rgba(edge,115),polygon(263,58,17,1))])
    fields=[(625,196,40,26,cyan),(626,72,29,19,pale,1),
            (627,39,33,20,gold,2),(628,39,33,19,dim,2),
            (629,ROSTER_NAME_WIDTH,27,19,pale),(630,222,22,14,gold),(631,222,22,14,dim),
            (632,252,34,20,gold,2),(633,280,26,14,pale,2),(634,280,25,16,cyan,2),
            (653,150,22,13,dim)]
    defs+=b''.join(edit(*v) for v in fields)
    # MainMenuButton uses the 229x47 bracket sprite (366) and gold/cyan text.
    defs+=plate(623,280,49,[(rgba(0x0b2d3e,225),polygon(0,0,280,49,8)),
        (rgba(0x103748,160),polygon(2,2,276,22,7)),
        (rgba(0x43899a),polygon(0,0,19,2)),(rgba(0x43899a),polygon(261,47,19,2))])
    defs+=sprite(635,place(623,1,0,0)+native_skin(366,2,0,0,280,49,229,47,'glow')+place(632,3,14,8,'caption'))
    for sid,width,height,size in [(639,134,30,15),(643,112,25,13),(648,134,30,15)]:
        defs+=plate(sid,width,height,[(rgba(0x427887,215),polygon(0,0,width,height,5)),
            (rgba(0x0c2e3c,245),polygon(1,1,width-2,height-2,4))])
        defs+=plate(sid+1,width,height,[(rgba(0x237387,170),polygon(0,0,width,height,5))])
        defs+=edit(sid+2,width,height-4,size,SECONDARY,2)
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

# The verified base panel inherits 230 chapter constants. Its selector
# invokes fcRoster.selectChapter through entries 230 and 231. Reserve those
# indices without embedding the chapter's strings in the installer.
CHAPTER_CONSTANTS = 230


def badge():
    field = edit(637, 228, 26, 15, 0x98ecfa)
    field = field.replace(bytes([13,49])+short(93), bytes([141,49])+short(93))
    return swf_tag(37, field[6:] + ('FoC Co-op  '+VERSION).encode() + b'\0')


def compile_panel():
    assembler = Asm(op(136, short(0)), 0)
    # Bytes outside UTF-8 cannot match a string passed to Asm.val().
    assembler.pool = [b'\xff'] * CHAPTER_CONSTANTS
    encoded = panel_actions(assembler)
    additions = assembler.pool[CHAPTER_CONSTANTS:]
    if additions[:2] != [b'fcRoster', b'selectChapter']:
        raise ValueError('chapter callback constants changed')
    actions = encoded[3+h(encoded, 1):]
    constants = b''.join(value + b'\0' for value in additions)
    sections = (layout(), constants, actions, badge())
    if not all(0 < len(item) <= 65535 for item in sections):
        raise ValueError('invalid Co-op panel section')
    return pack('<4s5I', b'FCP1', len(assembler.pool), *map(len, sections)) + b''.join(sections)
