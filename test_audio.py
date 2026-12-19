"""Use the compiled mod classes with a settings fixture instead of launching Minecraft."""
from pathlib import Path
import tempfile, subprocess, os
root = Path(__file__).resolve().parent
with tempfile.TemporaryDirectory() as tmp:
    path=Path(tmp)
    (path/'Flashback.java').write_text('''package com.moulberry.flashback;
public class Flashback {
    public static final Flashback LOGGER = new Flashback();
    public void warn(String s, Object... args){throw new AssertionError(s);}
    public static boolean isExporting(){return false;}
    public Flashback recording=this;
    public int micVolume=100,appVolume=100;
    public static Flashback getConfig(){return new Flashback();}
}''')
    cp=os.pathsep.join([tmp,str(root/'build/out'),str(root/'build/access.jar'),*(str(p) for p in (root/"build/libs").rglob("*.jar") if "fatjar" not in p.name)])
    subprocess.run(["javac","-proc:none",'-cp',cp,'-d',tmp,path/'Flashback.java',root/'src/ReplayAudio.java',root/'tests/AudioTest.java'],check=True)
    subprocess.run(['java','-ea','-cp',cp,'com.moulberry.flashback.capture.AudioTest',tmp],check=True)
