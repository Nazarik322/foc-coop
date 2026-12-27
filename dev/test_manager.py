"""Exercise the actual WinForms manager in an invisible test window on isolated copies."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

DRIVER=r"""
using System;
using System.IO;
using System.Windows.Forms;
using System.Reflection;
using System.Diagnostics;
class Driver {
    [STAThread] static int Main(string[] args) {
        string root=Path.GetFullPath(args[1]);
        if(Path.GetFileName(root)!="Mock FoC" || !File.Exists(Path.Combine(root,"test.fixture"))) return 3;
        var assembly=Assembly.LoadFrom(Path.GetFullPath(args[0]));
        var t=assembly.GetType("PlaytestSetup",true);
        using(var form=(Form)Activator.CreateInstance(t,true)) {
            var flags=BindingFlags.Instance|BindingFlags.NonPublic;
            var folder=(TextBox)t.GetField("folder",flags).GetValue(form);
            var status=(Label)t.GetField("status",flags).GetValue(form);
            var button=(Button)t.GetField(args[2],flags).GetValue(form);
            form.ShowInTaskbar=false;
            form.Opacity=0;
            folder.Text=root;
            form.Show();
            if(folder.Text!=root || !button.Enabled) return 4;
            button.PerformClick();
            var timer=Stopwatch.StartNew();
            while(!form.Enabled && timer.ElapsedMilliseconds<90000) {
                Application.DoEvents();
                System.Threading.Thread.Sleep(15);
            }
            if(!form.Enabled || status.ForeColor!=System.Drawing.Color.DarkGreen) {
                Console.WriteLine(status.Text);return 5;
            }
        }
        return 0;
    }
}
"""

def sha(data):
    return hashlib.sha256(data).hexdigest()

def test(manager,game,original=None):
    manager=manager.resolve()
    cooked=game/'TransGame/CookedPC'
    live=game/'Binaries'
    with tempfile.TemporaryDirectory() as work:
        tmp=Path(work)
        root=tmp/'Mock FoC'
        dst=root/'Binaries'
        menu=root/'TransGame/CookedPC'
        menu.mkdir(parents=True)
        dst.mkdir()
        (root/'test.fixture').touch()
        shutil.copyfile(live/'TFOC.exe',dst/'TFOC.exe')
        relay=dst/'foc_relay'
        relay.mkdir()
        for name in ('dinput8.dll','foc_relay/FoCRelay.exe','foc_relay/steam_api.dll',
                     'foc_relay/dev-1.0.8.txt','foc_relay/steam_appid.txt'):
            shutil.copyfile(live/name,dst/name)
        archives=['UI_FrontEnd_m.xxx','UI_Lobby_m.xxx','UI_Lobby_ESC_m.xxx']
        clean=[]
        for i,name in enumerate(archives):
            ext='.foc-ui061.original' if i else '.foc-preview02.original'
            for suffix in ('',ext,'.foc-dev108.previous'):
                shutil.copyfile(cooked/(name+suffix),menu/(name+suffix))
            clean.append(sha((menu/(name+ext)).read_bytes()))
        def snapshot():
            return {f.name:sha(f.read_bytes()) for f in relay.iterdir()}
        before=snapshot()
        src=tmp/'Click.cs'
        src.write_text(DRIVER)
        app=tmp/'Click.exe'
        csc=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework/v4.0.30319/csc.exe'
        subprocess.run([csc,'/nologo','/platform:x86','/r:System.Windows.Forms.dll',
                        '/r:System.Drawing.dll','/out:'+str(app),src],check=True)
        def click(action):
            subprocess.run([app,manager,root,action],check=True,timeout=100,creationflags=subprocess.CREATE_NO_WINDOW)
            assert snapshot()==before
            if action=='remove':
                assert not (dst/'dinput8.dll').exists()
                assert [sha((menu/x).read_bytes()) for x in archives]==clean
            else:
                assert 'foc_relay_109'.encode('utf-16le') in (dst/'dinput8.dll').read_bytes()
                assert (dst/'foc_relay_109/dev-1.0.9.txt').exists()
                assert sha((menu/archives[0]).read_bytes())!=clean[0]
        for action in ['remove','install','install','remove','install','remove']:
            click(action)
        print('PASS: WinForms remove 1.0.8, install, repair, remove, reinstall, original Steam menus and unchanged legacy relay')
        if original:
            # Exercise migration from the pinned 1.0.9 release, without executing its installer.
            base=original.read_bytes()
            assert sha(base)=='2d5ea9c2a29cec1ab2552c1fe41b103e570f9be0381d7758e1b86a59fc9d133a'
            click('install')
            manifest='FoC Co-op Dev 1.0.9\n'
            for offset,size,name in [(11492,570368,'dinput8.dll'),(581868,199680,r'foc_relay\FoCRelay.exe'),(781556,274584,r'foc_relay\steam_api.dll')]:
                data=base[offset:offset+size]
                assert data[:2]==b'MZ'
                (dst/name).write_bytes(data)
                manifest+=sha(data)+'  '+name+'\n'
            (relay/'dev-1.0.8.txt').unlink()
            (relay/'dev-1.0.9.txt').write_bytes(manifest.encode('ascii'))
            for name in ['dev-1.0.9.txt','FoCRelay.exe','steam_api.dll']:
                (dst/'foc_relay_109'/name).unlink()
            before=snapshot()
            click('install')
            click('remove')
            print('PASS: WinForms migration from released 1.0.9, same-version removal')

if __name__=='__main__':
    test(*(Path(a) for a in sys.argv[1:]))
