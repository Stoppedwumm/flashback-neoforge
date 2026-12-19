import re, zipfile, glob, struct

lines = open("client_mappings.bin").read().splitlines()
c = {
    x.split()[0].replace(".", "/"): x.split()[-1][:-1]
    for x in lines
    if x and x[0] not in " #"
}
d = {v: k for k, v in c.items()}


def desc(t):
    a = t.count("[]")
    t = t.replace("[]", "").replace(".", "/")
    return "[" * a + dict(
        zip("void boolean byte char short int long float double".split(), "VZBCSIJFD")
    ).get(t, "L" + c.get(t, t) + ";")


m = {}
for x in lines:
    if x.startswith("#"):
        continue
    if not x.startswith(" "):
        o = x.split()[-1][:-1]
        continue
    t, n, _, b = re.sub("^ +(?:[0-9]+:[0-9]+:)?", "", x).split()
    sig = desc(t)
    if "(" in n:
        n, args = n.split("(")
        sig = "(" + "".join(desc(i) for i in args[:-1].split(",") if i) + ")" + sig
    m[o, b, sig] = n
names = {}
for x in (
    zipfile.ZipFile("inter.jar")
    .read("mappings/mappings.tiny")
    .decode()
    .splitlines()[1:]
):
    a = x.split()
    if a[0] == "c":
        _, o, k = a
        names[k] = d.get(o, o)
    else:
        _, sig, b, k = a
        if (o, b, sig) in m and k.startswith(("method_", "field_", "comp_")):
            names[k] = m[o, b, sig]


def fix(b):
    i = 10
    r = b[:10]
    j = 1
    while j < int.from_bytes(b[8:10]):
        t = b[i]
        p = i
        i += 1
        j += 1
        if t == 1:
            l = int.from_bytes(b[i : i + 2])
            i += 2
            s = re.sub(
                rb"net/minecraft/class_\d+(?:\$[\w$]+)*|(?:method|field|comp)_\d+",
                lambda a: names.get(a[0].decode(), a[0].decode()).encode(),
                b[i : i + l],
            )
            r += b"\1" + len(s).to_bytes(2) + s
            i += l
        else:
            i += {
                3: 4,
                4: 4,
                5: 8,
                6: 8,
                7: 2,
                8: 2,
                9: 4,
                10: 4,
                11: 4,
                12: 4,
                15: 3,
                16: 2,
                17: 4,
                18: 4,
                19: 2,
                20: 2,
            }[t]
            j += t in (5, 6)
            r += b[p:i]
    return r + b[i:]


z = zipfile.ZipFile(glob.glob("META-INF/jars/lattice*")[0])
with zipfile.ZipFile("lattice.jar", "w") as w:
    for f in z.namelist():
        if f.startswith(("META-INF", "fabric.mod")):
            continue
        b = z.read(f)
        w.writestr(f, fix(b) if f.endswith(".class") else b)
