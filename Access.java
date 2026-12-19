import java.nio.file.*;
import java.util.*;
import java.util.zip.*;
import org.objectweb.asm.*;

class Access {
  static Map<String, Boolean> rules = new HashMap<>();

  static int access(String k, int a) {
    return rules.containsKey(k) ? (a & ~(6 | (rules.get(k) ? 16 : 0))) | 1 : a;
  }

  public static void main(String[] args) throws Exception {
    for (String line : Files.readAllLines(Path.of(args[0]))) {
      String[] x = line.trim().split("\\s+");
      if (x.length < 3 || line.startsWith("#") || line.startsWith("accessWidener")) continue;
      String key =
          x[2] + (x[1].equals("class") ? "" : " " + x[3] + (x[1].equals("method") ? x[4] : ""));
      rules.merge(key, !x[0].equals("accessible"), Boolean::logicalOr);
    }
    try (var out = new java.io.PrintWriter("at.cfg")) {
      rules.forEach(
          (k, v) -> {
            String[] a = k.split(" ");
            out.println(
                (v ? "public-f " : "public ")
                    + a[0].replace('/', '.')
                    + (a.length > 1 ? " " + a[1] : ""));
          });
    }
    try (var z = new ZipFile("patched.jar");
        var w = new ZipOutputStream(Files.newOutputStream(Path.of("access.jar")))) {
      for (var f : Collections.list(z.entries())) {
        if (!f.getName().endsWith(".class")) continue;
        var b = z.getInputStream(f).readAllBytes();
        var r = new ClassReader(b);
        var c = new ClassWriter(r, 0);
        String o = r.getClassName();
        r.accept(
            new ClassVisitor(Opcodes.ASM9, c) {
              public void visit(int v, int a, String n, String s, String p, String[] i) {
                super.visit(v, access(n, a), n, s, p, i);
              }

              public void visitInnerClass(String n, String p, String i, int a) {
                super.visitInnerClass(n, p, i, access(n, a));
              }

              public FieldVisitor visitField(int a, String n, String d, String s, Object v) {
                return super.visitField(access(o + " " + n, a), n, d, s, v);
              }

              public MethodVisitor visitMethod(int a, String n, String d, String s, String[] e) {
                return super.visitMethod(access(o + " " + n + d, a), n, d, s, e);
              }
            },
            0);
        w.putNextEntry(new ZipEntry(f.getName()));
        w.write(c.toByteArray());
      }
    }
  }
}
