"""Rebuild and exercise the native mod offline. No Steam client or game launch."""
from pathlib import Path
import subprocess
import sys

def main(root):
    here = Path(__file__).resolve().parent
    for path in ('build.bat', 'relay/build_relay.bat'):
        subprocess.run(['cmd.exe','/d','/c',path.replace('/','\\')],cwd=root,check=True,timeout=240)
    for name in ('hotpath','campaign','movement','netqueue','activity','gfx','stream','ready','transport','invite','party'):
        subprocess.run([sys.executable,here/('test_'+name+'.py'),root],check=True,timeout=120)
    print('Native offline checks passed. Real gameplay and Steam were not tested.')

if __name__ == '__main__':
    main(Path(sys.argv[1] if len(sys.argv)>1 else '.').resolve())
