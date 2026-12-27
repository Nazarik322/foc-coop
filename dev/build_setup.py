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
        relay.mkdir()
        appid=relay/'steam_appid.txt'
        marker=relay/'playtest-1.0.2.txt'
        appid.write_bytes(b'480')
        run(ok=False)
        assert appid.read_bytes()==b'480' and not mod.exists()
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
        before={f:digest(f) for f in [*legacy,marker]}
        with marker.open('rb'):
            run(ok=False)
        assert all(digest(f)==h for f,h in before.items()) and not list(bin.glob('foc-setup-*'))
        run()
        assert not appid.exists() and not marker.exists()
        patched=[digest(f) for f in targets]
        assert patched[0]!=clean[0] and patched[1:]==clean[1:]
        expect(patched,clean)
        run('--remove')
        assert not mod.exists() and not relay.exists()
        expect(clean,None)
        run()
        run()
        for src,target in zip(payload,[mod,relay/'FoCRelay.exe',relay/'steam_api.dll']):
            assert digest(src)==digest(target)
        assert not appid.exists()
        (relay/'game.log').write_bytes(b'keep')
        # A sharing violation during removal must put the already moved files back.
        with (relay/'steam_api.dll').open('rb'):
            run('--remove',False)
        assert digest(mod)==digest(payload[0]) and digest(relay/'FoCRelay.exe')==digest(payload[1])
        assert (relay/'dev-1.0.9.txt').exists() and not list(bin.glob('foc-setup-*'))
        mod.write_bytes(b'changed')
        run('--remove',False)
        assert mod.read_bytes()==b'changed' and (relay/'FoCRelay.exe').exists()
        shutil.copyfile(payload[0],mod)
        run('--remove')
        assert not mod.exists() and set(relay.iterdir())=={relay/'game.log'}
        assert original.read_bytes()==b'preserve game library' and digest(exe)==game_hash
        assert not list(bin.glob('foc-setup-*'))
        expect(clean,None)
        for f,backup in zip(targets,stock):
            shutil.copyfile(f,backup)
        def setup103():
            mod.write_bytes(b'previous Dev proxy')
            legacy[1].write_bytes(b'previous Dev relay')
            shutil.copyfile(payload[2],legacy[2])
            old=relay/'dev-1.0.3.txt'
            old.write_bytes(('FoC Co-op Dev 1.0.3\n'+''.join(
                digest(f)+'  '+str(f.relative_to(bin))+'\n' for f in legacy[:3])).encode('ascii'))
            return old
        # Upgrade a copy of the active 1.0.4 install without executing old binaries.
        live=game.resolve().parent
        rev=108 if (live/'foc_relay/dev-1.0.8.txt').exists() else 107 if (live/'foc_relay/dev-1.0.7.txt').exists() else 106 if (live/'foc_relay/dev-1.0.6.txt').exists() else 105 if (live/'foc_relay/dev-1.0.5.txt').exists() else 104
        old104=live/f'foc_relay/dev-1.0.{rev-100}.txt' 
        if old104.exists():
            for dst in [*legacy[:3],relay/old104.name]:
                shutil.copyfile(live/dst.relative_to(bin),dst)
            for dst in targets:
                oldsave=dst.with_name(dst.name+f'.foc-dev{rev}.previous')
                shutil.copyfile(dst,oldsave)
                shutil.copyfile(menu/dst.name,dst)
            with targets[1].open('rb'):
                run(ok=False)
            assert (relay/old104.name).exists() and not any(f.exists() for f in saved)
            pre=[digest(f) for f in [*legacy[:3],relay/old104.name]]
            run()
            expect(patched,clean)
            assert not (relay/old104.name).exists()
            run('--remove')
            expect(clean,None)
            if rev==108:
                backup,=bin.glob('FoC-backup-108-*')
                assert [digest(backup/f'old{i}') for i in range(4)]==pre
            print(f'PASS 1.0.{rev-100} upgrade and rollback')
        version=setup103()
        mod.write_bytes(b'foreign')
        run(ok=False)
        assert mod.read_bytes()==b'foreign' and version.exists()
        mod.write_bytes(b'previous Dev proxy')
        run()
        assert not version.exists()
        expect(patched,clean)
        run('--remove')
        expect(clean,None)
        # 1.0.3 retained 0.6.6 in .previous files. Preserve that uninstall target.
        source=[next((menu/name for name in (old.name,active.name+".foc-dev108.previous",active.name+".foc-dev107.previous",active.name+".foc-dev106.previous",active.name+".foc-dev105.previous",active.name+".foc-dev104.previous",active.name) if (menu/name).exists()))
                for old,active in zip(prior,targets)]
        if [digest(f) for f in source]!=clean:
            for src,dst in zip(source,prior):
                shutil.copyfile(src,dst)
            previous=[digest(f) for f in prior]
            assert patched[0]!=previous[0], 'FrontEnd unchanged from 0.6.6'
            version=setup103()
            with targets[-1].open('rb'):
                run(ok=False)
            expect(clean,None)
            assert [digest(f) for f in prior]==previous and version.exists()
            assert mod.read_bytes()==b'previous Dev proxy'
            run()
            expect(patched,previous)
            assert not version.exists() and not any(f.exists() for f in prior)
            run('--remove')
            expect(previous,None)
            assert not mod.exists()
            stock[-1].write_bytes(b'foreign')
            run(ok=False)
            assert not mod.exists()
            shutil.copyfile(menu/stock[-1].name,stock[-1])
            run()
            run()
            expect(patched,previous)
            with targets[-1].open('rb'):
                run('--remove',False)
            expect(patched,previous)
            assert digest(mod)==digest(payload[0])
            run('--remove')
            expect(previous,None)
            assert not mod.exists()
            print('PASS 0.6.6 menu: 1.0.3 retained backups, invalid backup, failed install/remove rollback, idempotency, restore')
        print('PASS setup: wrong build, conflicts, migration, install, idempotency, hashes, rollback, changed files, uninstall')

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('native',type=Path,help='repository root containing build and relay/build')
    parser.add_argument('api',type=Path,help='Steamworks.NET 2025.164.1 Windows-x86 steam_api.dll')
    parser.add_argument('--test-exe',type=Path,help='TFOC.exe copied for offline install tests, never run')
    parser.add_argument('--test-menu',type=Path,help='copy stock or 0.6.6 CookedPC fixtures to an isolated test directory')
    parser.add_argument('--out',type=Path,default=HERE/'local/FoCCoopSetup-1.0.9-Dev.exe')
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
