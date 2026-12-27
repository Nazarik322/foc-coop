"""Build the WinForms playtest installer and optionally exercise it on an isolated copy."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE=Path(__file__).resolve().parent
API_HASH='fdafb7c65ec7d4182b42bf92cc8671c68e4dc547cc6e613899d2618a47eb65da'

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def smoke(setup,game,payload,menu=None):
    if not __debug__:
        raise RuntimeError('Assertions required')
    with tempfile.TemporaryDirectory() as d:
        root=Path(d)/'Mock game'
        bin=root/'Binaries'
        bin.mkdir(parents=True)
        exe=bin/'TFOC.exe'
        original=bin/'Steam_api.dll'
        original.write_bytes(b'preserve game library')
        mod=bin/'dinput8.dll'
        relay=bin/'foc_relay'
        def run(action='--install',ok=True):
            code=subprocess.run([setup,action,root],timeout=90,creationflags=subprocess.CREATE_NO_WINDOW).returncode
            assert code==(0 if ok else 1),(action,code,ok)
        exe.write_bytes(b'wrong version')
        run(ok=False)
        assert not mod.exists()
        shutil.copyfile(game,exe)
        game_hash=digest(exe)
        # Always exercise real menu packages, but only on copies.
        menu=menu or game.resolve().parent.parent/'TransGame/CookedPC'
        cooked=root/'TransGame/CookedPC'
        cooked.mkdir(parents=True)
        targets=[cooked/name for name in ('UI_FrontEnd_m.xxx','UI_Lobby_m.xxx','UI_Lobby_ESC_m.xxx')]
        stock=[f.with_name(f.name+('.foc-preview02.original' if i==0 else '.foc-ui061.original'))
               for i,f in enumerate(targets)]
        prior=[f.with_name(f.name+'.foc-dev103.previous') for f in targets]
        saved=[f.with_name(f.name+'.foc-dev109.previous') for f in targets]
        for f,backup in zip(targets,stock):
            src=menu/backup.name
            shutil.copyfile(src if src.is_file() else menu/f.name,f)
        clean=[digest(f) for f in targets]
        def expect(active,backups):
            assert [digest(f) for f in targets]==active
            assert all(f.exists()==(backups is not None) for f in saved)
            if backups is not None:
                assert [digest(f) for f in saved]==backups
            assert not list(bin.glob('foc-setup-*'))
        mod.write_bytes(b'foreign')
        run(ok=False)
        assert mod.read_bytes()==b'foreign' and not relay.exists()
        mod.unlink()
        # No writes to foreign programs, existing logs or another relay profile.
        relay.mkdir()
        appid=relay/'steam_appid.txt'
        marker=relay/'playtest-1.0.2.txt'
        appid.write_bytes(b'480')
        legacy=[mod,relay/'FoCRelay.exe',relay/'steam_api.dll',appid]
        mod.write_bytes(b'legacy proxy')
        legacy[1].write_bytes(b'legacy relay')
        shutil.copyfile(payload[2],legacy[2])
        marker.write_bytes(('FoC Co-op Playtest 1.0.2\n'+''.join(
            digest(f)+'  '+str(f.relative_to(bin))+'\n' for f in legacy)).encode('ascii'))
        appid.write_bytes(b'foreign')
        run(ok=False)
        assert appid.read_bytes()==b'foreign' and mod.read_bytes()==b'legacy proxy'
        appid.write_bytes(b'480')
        managed=bin/'foc_relay_109'
        current=[mod,managed/'FoCRelay.exe',managed/'steam_api.dll',managed/'dev-1.0.9.txt']
        def state(folder):
            return {f.name:digest(f) for f in folder.iterdir() if f.is_file()}
        def unmodified():
            assert digest(exe)==game_hash and original.read_bytes()==b'preserve game library'
            assert state(relay)==before
        def removed():
            expect(clean,None)
            assert not any(f.exists() for f in current)
            unmodified()
        def installed():
            expect(patched,clean)
            assert [digest(f) for f in current[:3]]==[digest(f) for f in payload]
            assert current[3].exists() and not (managed/'steam_appid.txt').exists()
            unmodified()
        before=state(relay)
        with mod.open('rb'):
            run(ok=False)
        expect(clean,None)
        assert not managed.exists() and mod.read_bytes()==b'legacy proxy'
        unmodified()
        run()
        patched=[digest(f) for f in targets]
        assert patched[0]!=clean[0] and patched[1:]==clean[1:]
        installed()
        run('--remove')
        removed()
        run('--remove')
        removed()
        run()
        run()
        installed()
        (managed/'game.log').write_bytes(b'keep')
        with current[2].open('rb'):
            run('--remove',False)
        installed()
        mod.write_bytes(b'changed')
        run('--remove',False)
        run(ok=False)
        assert mod.read_bytes()==b'changed' and current[1].exists()
        shutil.copyfile(payload[0],mod)
        current[1].unlink()
        run()
        installed()
        run('--remove')
        removed()
        assert set(managed.iterdir())=={managed/'game.log'}
        (managed/'steam_appid.txt').write_bytes(b'unrelated')
        run(ok=False)
        removed()
        (managed/'steam_appid.txt').unlink()
        marker.unlink()
        for f,backup in zip(targets,stock):
            shutil.copyfile(f,backup)
        live=game.resolve().parent
        old104=next((x for x in (live/'foc_relay').glob('dev-1.0.?.txt') if x.stem[-1] in '456789'),None)
        if old104:
            rev=100+int(old104.stem[-1])
            for dst in [*legacy[:3],relay/old104.name]:
                shutil.copyfile(live/dst.relative_to(bin),dst)
            for dst in targets:
                oldsave=dst.with_name(dst.name+f'.foc-dev{rev}.previous')
                shutil.copyfile(menu/oldsave.name,oldsave)
                shutil.copyfile(menu/dst.name,dst)
            (relay/'relay.status').write_bytes(b'old status')
            (relay/'dialog.mock').write_bytes(b'old test data')
            before=state(relay)
            previous=state(cooked)
            proxy=digest(mod)
            with mod.open('rb'):
                run(ok=False)
            assert state(cooked)==previous and digest(mod)==proxy
            unmodified()
            run()
            installed()
            assert any(digest(f)==proxy for f in bin.glob('FoC-backup-*/*dinput8.dll.bak'))
            run('--remove')
            removed()
            run()
            installed()
            run('--remove')
            removed()
            print(f'PASS 1.0.{rev-100} with stale relay id, menu migration, rollback, restore to Steam and reinstall')
            (relay/old104.name).unlink()
        mod.write_bytes(b'previous Dev proxy')
        legacy[1].write_bytes(b'previous Dev relay')
        old=relay/'dev-1.0.3.txt'
        old.write_bytes(('FoC Co-op Dev 1.0.3\n'+''.join(
            digest(f)+'  '+str(f.relative_to(bin))+'\n' for f in legacy[:3])).encode('ascii'))
        before=state(relay)
        mod.write_bytes(b'foreign')
        run(ok=False)
        assert mod.read_bytes()==b'foreign'
        mod.write_bytes(b'previous Dev proxy')
        source=[next((menu/name for name in (old.name,active.name+".foc-dev108.previous",active.name+".foc-dev107.previous",active.name+".foc-dev106.previous",active.name+".foc-dev105.previous",active.name+".foc-dev104.previous",active.name) if (menu/name).exists()))
                for old,active in zip(prior,targets)]
        if [digest(f) for f in source]!=clean:
            for src,dst in zip(source,prior):
                shutil.copyfile(src,dst)
            previous=state(cooked)
            with prior[-1].open('rb'):
                run(ok=False)
            assert state(cooked)==previous and mod.read_bytes()==b'previous Dev proxy'
            run()
            installed()
            run('--remove')
            removed()
            for src,dst in zip(source,targets):
                shutil.copyfile(src,dst)
            stock[-1].write_bytes(b'foreign')
            run(ok=False)
            assert not mod.exists()
            shutil.copyfile(menu/stock[-1].name,stock[-1])
            run()
            installed()
            with saved[-1].open('rb'):
                run('--remove',False)
            installed()
            run('--remove')
            removed()
            print('PASS 0.6.6 and 1.0.3 backups: lock, bad original, install, stock restore')
        else:
            run('--remove')
            removed()
        print('PASS manager: wrong build, conflicts, isolation, partial repair, rollback, reinstall, repeated uninstall')

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('native',type=Path,help='repository root containing build and relay/build')
    parser.add_argument('api',type=Path,help='Steamworks.NET 2025.164.1 Windows-x86 steam_api.dll')
    parser.add_argument('--test-exe',type=Path,help='TFOC.exe copied for offline install tests, never run')
    parser.add_argument('--test-menu',type=Path,help='copy stock or 0.6.6 CookedPC fixtures to an isolated test directory')
    parser.add_argument('--out',type=Path,default=HERE/'local/FoCCoopManager-1.0.9-Dev.exe')
    args=parser.parse_args()
    root=args.native.resolve()
    payload=[root/'build/dinput8.dll',root/'relay/build/FoCRelay.exe',args.api.resolve()]
    out=args.out.resolve()
    out.parent.mkdir(parents=True,exist_ok=True)
    csc=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework/v4.0.30319/csc.exe'
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        setup=Path(temp)/out.name
        # A concurrent native rebuild must not change the inputs while checking rollback.
        payload=[Path(shutil.copyfile(f,Path(temp)/f.name)) for f in payload]
        if 'foc_relay_109'.encode('utf-16le') not in payload[0].read_bytes():
            raise ValueError('Rebuild the manager proxy with the isolated relay directory')
        if digest(payload[2])!=API_HASH:
            raise ValueError('Refusing unverified or mock Steam library')
        subprocess.run([csc,'/nologo','/target:winexe','/platform:x86','/optimize+','/codepage:65001',
                        '/r:System.Windows.Forms.dll','/r:System.Drawing.dll','/out:'+str(setup),
                        *['/resource:'+str(f)+','+name for f,name in zip(payload,['dinput8.dll','FoCRelay.exe','steam_api.dll'])],
                        HERE/'PlaytestSetup.cs',HERE/'PartyPatch.cs'],check=True,timeout=60)
        if args.test_exe:
            smoke(setup,args.test_exe,payload,args.test_menu)
        setup.replace(out)
    print(out,digest(out))

if __name__=='__main__':
    main()
