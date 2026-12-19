"""Build the client mod locally from checksum-verified inputs. Requires JDK 21."""

from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from zipfile import ZipFile, ZIP_DEFLATED
import hashlib, json, os, shutil, subprocess, sys, urllib.request, time

root = Path(__file__).resolve().parent
cache = root / "build"
cache.mkdir(exist_ok=True)
os.chdir(cache)


def get(item):
    name, info = item
    path = Path(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    algo = "sha256" if "sha256" in info else "sha1"

    def valid(p):
        return (
            p.exists() and hashlib.new(algo, p.read_bytes()).hexdigest() == info[algo]
        )

    if valid(path):
        return
    links = [info["url"]]
    if "path" in info:
        links += [
            "https://repo.maven.apache.org/maven2/" + info["path"],
            "https://maven.neoforged.net/releases/" + info["path"],
        ]
    tmp = path.with_suffix(".partial")
    print("Fetching", name, flush=True)
    for attempt in range(3):
        for url in dict.fromkeys(links):
            if not url:
                continue
            try:
                with urllib.request.urlopen(
                    urllib.request.Request(
                        url,
                        headers={"User-Agent": "Stoppedwumm/flashback-neoforge build"},
                    ),
                    timeout=120,
                ) as stream, tmp.open("wb") as out:
                    shutil.copyfileobj(stream, out)
                if valid(tmp):
                    tmp.replace(path)
                    return
                error = "checksum mismatch"
            except OSError as exc:
                error = str(exc)
        time.sleep(2**attempt)
    raise RuntimeError(f"{name}: {error}")


def fetch(items):
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(get, items.items()))


def run(*args):
    subprocess.run([str(a) for a in args], check=True)


def extract_one(z, pattern, dest):
    import fnmatch

    (name,) = [n for n in z.namelist() if fnmatch.fnmatch(n, pattern)]
    Path(dest).write_bytes(z.read(name))


if sys.platform == "darwin":
    run("bash", root / "audio/mac.sh")
elif not Path("mac-audio.zip").exists():
    raise SystemExit("Place the macOS helper artifact mac-audio.zip in build/ first. See README.md.")

inputs = json.loads((root / "inputs.json").read_text())
fetch(inputs)
original = next(k for k in inputs if k.startswith("upload/"))
mc = json.loads(Path("mc").read_text())
with ZipFile("installer.jar") as z:
    profile = json.loads(z.read("install_profile.json"))
    Path("patch").write_bytes(z.read("data/client.lzma"))
artifacts = {
    i["name"]: i["downloads"]["artifact"]
    for doc in (mc, profile)
    for i in doc["libraries"]
    if "natives-" not in i["name"]
}
deps = {"libs/" + i["path"]: i for i in artifacts.values()}
deps.update(
    {key + ".bin": mc["downloads"][key] for key in ["client", "client_mappings"]}
)
fetch(deps)


def lib(prefix):
    (path,) = [
        "libs/" + v["path"] for k, v in artifacts.items() if k.startswith(prefix)
    ]
    return path


for folder in ["out", "port", "META-INF", *Path(".").glob("Flashback-*/")]:
    if Path(folder).is_dir():
        shutil.rmtree(folder)
with ZipFile("pinned.zip") as z:
    z.extractall(members=[n for n in z.namelist() if "/src/main/" in n])
with ZipFile(original) as z:
    for n in z.namelist():
        if n.startswith("META-INF/jars/"):
            z.extract(n)
with ZipFile(lib("net.neoforged:neoforge:")) as z:
    extract_one(z, "META-INF/jarjar/mixinextras-*.jar", "extra.jar")
Path("patched.jar").unlink(missing_ok=True)
run(
    "java",
    "-Xmx2g",
    "-jar",
    lib("net.neoforged.installertools:installertools:"),
    "--task",
    "PROCESS_MINECRAFT_JAR",
    "--input",
    "client.bin",
    "--input-mappings",
    "client_mappings.bin",
    "--output",
    cache / "patched.jar",
    "--extract-libraries-to",
    cache / "libs",
    "--neoform-data",
    lib("net.neoforged:neoform:"),
    "--apply-patches",
    "patch",
)
aw = next(Path(".").glob("Flashback-*/src/main/resources/flashback.accesswidener"))
Path("aw").write_text(aw.read_text() + """
accessible method net/minecraft/server/level/ServerPlayerGameMode setGameModeForPlayer (Lnet/minecraft/world/level/GameType;Lnet/minecraft/world/level/GameType;)V
accessible method net/minecraft/server/level/ServerLevel sendParticles (Lnet/minecraft/server/level/ServerPlayer;ZDDDLnet/minecraft/network/protocol/Packet;)Z
accessible method net/minecraft/client/renderer/RenderPipelines register (Lcom/mojang/blaze3d/pipeline/RenderPipeline;)Lcom/mojang/blaze3d/pipeline/RenderPipeline;
""")
run("javac", "-cp", "asm.jar", "-d", ".", root / "Access.java")
run("java", "-cp", os.pathsep.join([".", "asm.jar"]), "Access", "aw")
run(sys.executable, root / "lattice.py")
run(sys.executable, root / "port.py")
cp = [
    "access.jar",
    "ann.jar",
    "lattice.jar",
    "extra.jar",
    "optional/*",
    original,
    str(next(Path("META-INF/jars").glob("commons*"))),
]
cp += sorted(p for p in deps if p.endswith(".jar") and "fatjar" not in p)
run(
    "javac",
    "-J-Xmx2g",
    "-proc:none",
    "-g",
    "-encoding",
    "UTF-8",
    "-cp",
    os.pathsep.join(cp),
    "-d",
    "out",
    *sorted(Path("port").rglob("*.java")),
)
dest = Path("Flashback-0.39.10-NeoForge-21.11.48-r4.jar")
with ZipFile(dest.with_suffix(".tmp"), "w", ZIP_DEFLATED, compresslevel=2) as w:
    w.write("mac-audio.zip", "mac-audio.zip")
    for f in [original, cp[6], "lattice.jar"]:
        with ZipFile(f) as z:
            for n in z.namelist():
                if (
                    n.endswith("/")
                    or n in w.NameToInfo
                    or n.startswith(
                        (
                            "com/moulberry/flashback/",
                            "META-INF/jars/",
                            "fabric.mod",
                            "flashback.accesswidener",
                            "flashback.mixins",
                            "META-INF/MANIFEST",
                            "META-INF/maven/",
                            "META-INF/native-image",
                        )
                    )
                ):
                    continue
                data = z.read(n)
                if n.startswith("lattice") and n.endswith(".json"):
                    # Select the newest implementation of each widget mixin for 1.21.11.
                    d = json.loads(data)
                    d.pop("plugin", None)
                    d["client"] = [
                        i
                        for i in d["client"]
                        if n[7:-12] in ["1216", "1219", "12111"]
                        or (i == "MixinDropdownWidget" and "1206" in n)
                        or (
                            i
                            in [
                                "MixinWidgetWithText",
                                "multiversion.MixinMouseScrolled",
                            ]
                            and "1202" in n
                        )
                    ]
                    data = json.dumps(d)
                if n.startswith("assets/flashback/lang/") and n.endswith(".json"):
                    data = json.dumps(
                        {k: v for k, v in json.loads(data).items() if v is not None},
                        ensure_ascii=False,
                    )
                if n == "assets/flashback/lang/en_us.json":
                    data = json.dumps(json.loads(data) | json.loads((root / "audio/lang.json").read_text()))
                w.writestr(n, data)
    for p in sorted(Path("out").rglob("*.class")):
        w.write(p, p.relative_to("out"))
    w.write(root / "mods.toml", "META-INF/neoforge.mods.toml")
    w.write("at.cfg", "META-INF/accesstransformer.cfg")
    w.write("flashback.mixins.json")
with ZipFile(dest.with_suffix(".tmp")) as z:
    if z.testzip() or "fabric.mod.json" in z.namelist():
        raise ValueError("Invalid mod archive")
    m = json.loads(z.read("flashback.mixins.json"))
    for name in m["client"] + m["mixins"]:
        z.getinfo((m["package"] + "." + name).replace(".", "/") + ".class")
    for name in z.namelist():
        if (
            name.startswith("com/moulberry/flashback/")
            and name.endswith(".class")
            and b"net/fabricmc/" in z.read(name)
        ):
            raise ValueError(name)
    if b"ForgeVoicechatPlugin" not in z.read(
        "com/moulberry/flashback/compat/simple_voice_chat/SimpleVoiceChatPlugin.class"
    ):
        raise ValueError("Missing voice chat entry point")
dest.with_suffix(".tmp").replace(dest)
print(dest.absolute())
