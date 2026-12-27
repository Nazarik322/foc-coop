"""Run Campaign Trace WinForms buttons on an isolated copy of a managed Campaign install."""
from test_manager import DRIVER,sha
from pathlib import Path
import tempfile,subprocess,sys,shutil,os

def test(manager,game):
    with tempfile.TemporaryDirectory() as work:
        tmp=Path(work)
        root=tmp/'Mock FoC'
        dst=root/'Binaries'
        menu=root/'TransGame/CookedPC'
        menu.mkdir(parents=True)
        (dst/'foc_relay_109').mkdir(parents=True)
        (root/'test.fixture').touch()
        live=game/'Binaries'
        for name in ('TFOC.exe','dinput8.dll','foc_relay_109/FoCRelay.exe','foc_relay_109/steam_api.dll','foc_relay_109/dev-1.0.9.txt'):
            shutil.copyfile(live/name,dst/name)
        cooked=game/'TransGame/CookedPC'
        archives=['UI_FrontEnd_m.xxx','UI_Lobby_m.xxx','UI_Lobby_ESC_m.xxx']
        clean=[]
        for name in archives:
            for suffix in ('','.foc-dev109.previous'):
                shutil.copyfile(cooked/(name+suffix),menu/(name+suffix))
            clean.append(sha((menu/(name+'.foc-dev109.previous')).read_bytes()))
        src=tmp/'Click.cs'
        src.write_text(DRIVER)
        app=tmp/'Click.exe'
        csc=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework/v4.0.30319/csc.exe'
        subprocess.run([csc,'/nologo','/platform:x86','/r:System.Windows.Forms.dll',
                        '/r:System.Drawing.dll','/out:'+str(app),src],check=True)
        for action in ['install','install','remove','install','remove']:
            subprocess.run([app,manager.resolve(),root,action],check=True,timeout=100,creationflags=subprocess.CREATE_NO_WINDOW)
            if action=='remove':
                assert not (dst/'dinput8.dll').exists()
                assert [sha((menu/x).read_bytes()) for x in archives]==clean
            else:
                binary=(dst/'dinput8.dll').read_bytes()
                assert b'1.0.9 Dev Trace' in binary and b'solo_preview' in binary
                assert binary in manager.read_bytes()
        print('PASS: WinForms Campaign to Trace, repair, uninstall, reinstall, restore Steam menus')

if __name__=='__main__':
    test(*(Path(a) for a in sys.argv[1:]))
