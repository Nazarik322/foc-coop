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

def smoke(setup,game,payload):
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
        run()
        run()
        for src,target in zip(payload,[mod,relay/'FoCRelay.exe',relay/'steam_api.dll']):
            assert digest(src)==digest(target)
        assert (relay/'steam_appid.txt').read_bytes()==b'480'
        (relay/'game.log').write_bytes(b'keep')
        # A sharing violation during removal must put the already moved files back.
        with (relay/'steam_api.dll').open('rb'):
            run('--remove',False)
        assert digest(mod)==digest(payload[0]) and digest(relay/'FoCRelay.exe')==digest(payload[1])
        assert (relay/'playtest-1.0.2.txt').exists() and not list(bin.glob('foc-setup-*'))
        mod.write_bytes(b'changed')
        run('--remove',False)
        assert mod.read_bytes()==b'changed' and (relay/'FoCRelay.exe').exists()
        shutil.copyfile(payload[0],mod)
        run('--remove')
        assert not mod.exists() and set(relay.iterdir())=={relay/'game.log'}
        assert original.read_bytes()==b'preserve game library' and digest(exe)==game_hash
        assert not list(bin.glob('foc-setup-*'))
        print('PASS setup: wrong build, conflicts, install, idempotency, hashes, rollback, changed files, uninstall')

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('native',type=Path,help='repository root containing build and relay/build')
    parser.add_argument('api',type=Path,help='Steamworks.NET 2025.164.1 Windows-x86 steam_api.dll')
    parser.add_argument('--test-exe',type=Path,help='TFOC.exe copied for offline install tests, never run')
    parser.add_argument('--out',type=Path,default=HERE/'local/FoCCoopSetup-1.0.2.exe')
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
            smoke(setup,args.test_exe,payload)
        setup.replace(out)
    print(out,digest(out))

if __name__=='__main__':
    main()
