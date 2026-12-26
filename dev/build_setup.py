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
            code=subprocess.run([setup,action,root],timeout=30,creationflags=subprocess.CREATE_NO_WINDOW).returncode
            assert code==(0 if ok else 1),(action,code,ok)
        exe.write_bytes(b'wrong version')
        run(ok=False)
        assert not mod.exists()
        shutil.copyfile(game,exe)
        game_hash=digest(exe)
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
        run('--remove')
        assert not mod.exists() and not relay.exists()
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
        assert (relay/'dev-1.0.3.txt').exists() and not list(bin.glob('foc-setup-*'))
        mod.write_bytes(b'changed')
        run('--remove',False)
        assert mod.read_bytes()==b'changed' and (relay/'FoCRelay.exe').exists()
        shutil.copyfile(payload[0],mod)
        run('--remove')
        assert not mod.exists() and set(relay.iterdir())=={relay/'game.log'}
        assert original.read_bytes()==b'preserve game library' and digest(exe)==game_hash
        assert not list(bin.glob('foc-setup-*'))
        if menu:
            cooked=root/'TransGame/CookedPC'
            cooked.mkdir(parents=True)
            targets=[cooked/name for name in ('UI_FrontEnd_m.xxx','UI_Lobby_m.xxx','UI_Lobby_ESC_m.xxx')]
            stock=[f.with_name(f.name+('.foc-preview02.original' if i==0 else '.foc-ui061.original'))
                   for i,f in enumerate(targets)]
            saved=[f.with_name(f.name+'.foc-dev103.previous') for f in targets]
            for f in targets+stock:
                shutil.copyfile(menu/f.name,f)
            before=[digest(f) for f in targets]
            clean=[digest(f) for f in stock]
            def expect(active,backups):
                assert [digest(f) for f in targets]==active
                assert [digest(f) for f in stock]==clean
                assert all(f.exists()==backups for f in saved)
                assert not list(bin.glob('foc-setup-*'))
            stock[-1].write_bytes(b'foreign')
            run(ok=False)
            assert not mod.exists()
            shutil.copyfile(menu/stock[-1].name,stock[-1])
            with targets[-1].open('rb'):
                run(ok=False)
            expect(before,False)
            assert not mod.exists()
            run()
            run()
            expect(clean,True)
            assert [digest(f) for f in saved]==before
            with targets[-1].open('rb'):
                run('--remove',False)
            expect(clean,True)
            assert digest(mod)==digest(payload[0])
            run('--remove')
            expect(before,False)
            assert not mod.exists()
            print('PASS 0.6.6 menu: invalid backup, failed install/remove rollback, idempotency, restore')
        print('PASS setup: wrong build, conflicts, migration, install, idempotency, hashes, rollback, changed files, uninstall')

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('native',type=Path,help='repository root containing build and relay/build')
    parser.add_argument('api',type=Path,help='Steamworks.NET 2025.164.1 Windows-x86 steam_api.dll')
    parser.add_argument('--test-exe',type=Path,help='TFOC.exe copied for offline install tests, never run')
    parser.add_argument('--test-menu',type=Path,help='copy 0.6.6 CookedPC fixtures to an isolated test directory')
    parser.add_argument('--out',type=Path,default=HERE/'local/FoCCoopSetup-1.0.3-Dev.exe')
    args=parser.parse_args()
    root=args.native.resolve()
    payload=[root/'build/dinput8.dll',root/'relay/build/FoCRelay.exe',args.api.resolve()]
    if digest(payload[2])!=API_HASH:
        raise ValueError('Refusing unverified or mock Steam library')
    out=args.out.resolve()
    out.parent.mkdir(parents=True,exist_ok=True)
    csc=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework/v4.0.30319/csc.exe'
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        setup=Path(temp)/out.name
        subprocess.run([csc,'/nologo','/target:winexe','/platform:x86','/optimize+','/codepage:65001',
                        '/r:System.Windows.Forms.dll','/r:System.Drawing.dll','/out:'+str(setup),
                        *['/resource:'+str(f)+','+name for f,name in zip(payload,['dinput8.dll','FoCRelay.exe','steam_api.dll'])],
                        HERE/'PlaytestSetup.cs'],check=True,timeout=60)
        if args.test_exe:
            smoke(setup,args.test_exe,payload,args.test_menu)
        setup.replace(out)
    print(out,digest(out))

if __name__=='__main__':
    main()
