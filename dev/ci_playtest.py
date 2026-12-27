"""Build the Windows playtest on a clean runner. Do not execute the bootstrap installer."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
NAME = 'FoCCoopTrace-1.0.9-Dev.exe'
BOOTSTRAP = 'd22f68a43733190004c2becfce11915f9a51c4180a002fbdde793211be46e801'
API = 'fdafb7c65ec7d4182b42bf92cc8671c68e4dc547cc6e613899d2618a47eb65da'
LOCAL_VC = r'C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars32.bat'

def digest(b):
    return hashlib.sha256(b).hexdigest()

def dependency(source):
    # Reuse only the pinned Steamworks.NET redistributable, never the game or mod code.
    if digest(source) != BOOTSTRAP:
        raise ValueError('Unexpected bootstrap hash')
    i = source.find(b'MZ', 4)
    while i != -1:
        size = int.from_bytes(source[i-4:i], 'little')
        if size == 274584 and digest(source[i:i+size]) == API:
            return source[i:i+size]
        i = source.find(b'MZ', i+2)
    raise ValueError('Missing Steam API dependency')

def main():
    vswhere = Path(os.environ['ProgramFiles(x86)'])/'Microsoft Visual Studio/Installer/vswhere.exe'
    vc = subprocess.check_output([vswhere,'-latest','-products','*','-requires',
        'Microsoft.VisualStudio.Component.VC.Tools.x86.x64','-find',r'VC\Auxiliary\Build\vcvars32.bat'],text=True).strip()
    if not vc or not Path(vc).is_file():
        raise RuntimeError('No MSVC x86 toolchain')
    api = dependency((ROOT/'playtest'/'FoCCoopSetup-1.0.2.exe').read_bytes())
    with tempfile.TemporaryDirectory() as work:
        stage = Path(work)
        for directory in ['src','third_party','relay','dev']:
            shutil.copytree(ROOT/directory,stage/directory,ignore=shutil.ignore_patterns('build','local','__pycache__'))
        shutil.copyfile(ROOT/'build.bat',stage/'build.bat')
        for script in [stage/'build.bat',stage/'relay/build_relay.bat',*(stage/'dev').glob('test_*.py')]:
            data = script.read_bytes()
            if LOCAL_VC.encode() in data:
                script.write_bytes(data.replace(LOCAL_VC.encode(),vc.encode()))
        (stage/'steam_api.dll').write_bytes(api)
        subprocess.run([sys.executable,'dev/test_native.py'],cwd=stage,check=True)
        subprocess.run([sys.executable,'dev/build_setup.py','.', 'steam_api.dll','--out',NAME],cwd=stage,check=True)
        exe = (stage/NAME).read_bytes()
        for item in ['build/dinput8.dll','relay/build/FoCRelay.exe','steam_api.dll']:
            if (stage/item).read_bytes() not in exe:
                raise RuntimeError('Missing rebuilt payload: '+item)
        if (stage/'relay/build/mock/steam_api.dll').read_bytes() in exe:
            raise RuntimeError('Mock library in installer')
        dll=(stage/'build/dinput8.dll').read_bytes()
        if b'1.0.9 Dev Trace' not in dll or b'solo_preview' not in dll or any(x in dll for x in [b'fakelogin',b'Spacewar',b'##storyEntry',b'SteamAppId'.decode().encode('utf-16le')]):
            raise RuntimeError('Unexpected version, old entry point or identity override')
        dest = ROOT/'dist'
        dest.mkdir(exist_ok=True)
        (dest/NAME).write_bytes(exe)
        (dest/(NAME+'.sha256')).write_text(digest(exe)+'  '+NAME+'\n',encoding='ascii')
        print('Verified Windows installer:',digest(exe))

if __name__ == '__main__':
    main()
