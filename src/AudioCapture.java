package com.moulberry.flashback.capture;

import com.moulberry.flashback.Flashback;
import com.moulberry.flashback.io.AsyncReplaySaver;
import java.io.*;
import java.net.*;
import java.nio.channels.*;
import java.nio.file.*;
import java.nio.file.attribute.PosixFilePermissions;
import java.security.*;
import java.util.*;
import java.util.zip.*;
import net.minecraft.client.Minecraft;
import net.minecraft.network.chat.Component;

public final class AudioCapture implements AutoCloseable {
  private final List<Input> inputs = new ArrayList<>();
  private final AsyncReplaySaver saver;
  private final Path folder;

  public AudioCapture(AsyncReplaySaver saver, Path folder) {
    this.saver = saver;
    this.folder = folder;
    var cfg = Flashback.getConfig().recording;
    if (!cfg.captureMic && !cfg.captureApp) return;
    if (!System.getProperty("os.name").startsWith("Mac")) {
      message("The microphone and app capture helper requires macOS 13 or later.");
      return;
    }
    if (cfg.captureMic) inputs.add(new Input("mic", 1, "default"));
    if (cfg.captureApp) {
      String name = Objects.toString(cfg.captureAppName, "").strip();
      if (name.isEmpty() || name.length() > 150 || name.chars().anyMatch(Character::isISOControl))
        message("Enter the name of an app in recording settings.");
      else inputs.add(new Input("app", 2, name));
    }
    for (Input in : inputs) in.start();
  }

  private static void message(String text) {
    Flashback.LOGGER.info("[Audio] {}", text);
    Minecraft mc = Minecraft.getInstance();
    mc.execute(() -> mc.gui.getChat().addMessage(Component.literal("[Flashback Audio] " + text)));
  }

  public void pause() {
    for (Input in : inputs) in.track.active(false);
  }

  public void tick(boolean wrote) {
    for (Input in : inputs) {
      if (in.failed) continue;
      in.track.active(wrote);
      if (wrote) {
        byte[] data = in.track.tick();
        saver.submit(
            writer -> {
              if (!in.failed)
                try {
                  in.track.append(folder, data);
                } catch (IOException e) {
                  in.fail(e);
                }
            });
      }
    }
  }

  public void close() {
    for (Input in : inputs) in.shutdown();
    for (Input in : inputs)
      saver.submit(
          writer -> {
            if (in.started)
              try {
                in.track.flush(folder);
              } catch (IOException e) {
                in.fail(e);
              }
          });
  }

  private static synchronized Path helper() throws Exception {
    byte[] zip;
    try (InputStream s = AudioCapture.class.getResourceAsStream("/mac-audio.zip")) {
      if (s == null) throw new IOException("Missing macOS helper");
      zip = s.readAllBytes();
    }
    String id =
        HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(zip)).substring(0, 20);
    Path dir =
        Path.of(
            System.getProperty("user.home"),
            "Library",
            "Application Support",
            "Flashback",
            "Capture",
            id);
    Path app = dir.resolve("Flashback Audio.app");
    Path binary = app.resolve("Contents/MacOS/Capture");
    if (Files.isExecutable(binary) && Files.exists(dir.resolve(".installed"))) return app;
    Files.createDirectories(dir);
    try (ZipInputStream in = new ZipInputStream(new ByteArrayInputStream(zip))) {
      for (ZipEntry e; (e = in.getNextEntry()) != null; ) {
        Path p = dir.resolve(e.getName()).normalize();
        if (!p.startsWith(app)) throw new IOException("Invalid helper path");
        if (e.isDirectory()) continue;
        Files.createDirectories(p.getParent());
        Files.copy(in, p, StandardCopyOption.REPLACE_EXISTING);
      }
    }
    Files.setPosixFilePermissions(binary, PosixFilePermissions.fromString("rwx------"));
    Files.writeString(dir.resolve(".installed"), id);
    return app;
  }

  private static final class Input implements Runnable {
    final PcmTrack track;
    final String target, label;
    volatile boolean stopped, failed, started;
    volatile SocketChannel socket;
    volatile ServerSocketChannel listener;

    Input(String name, int channels, String target) {
      this.target = target;
      this.label = channels == 1 ? "Microphone" : target;
      track = new PcmTrack(name, channels);
    }

    void start() {
      message(label + " capture requested. Audio will be saved in the replay.");
      Thread.ofPlatform().daemon().name("Flashback capture " + track.name).start(this);
    }

    void shutdown() {
      stopped = true;
      track.active(false);
      try {
        if (socket != null) socket.close();
      } catch (IOException ignored) {
      }
      try {
        if (listener != null) listener.close();
      } catch (IOException ignored) {
      }
    }

    void fail(Exception e) {
      failed = true;
      shutdown();
      message(label + " capture stopped: " + e.getMessage());
      Flashback.LOGGER.warn("Capture error", e);
    }

    public void run() {
      Path dir = null;
      try {
        Path app = helper();
        if (stopped) return;
        dir =
            Files.createTempDirectory(
                Path.of("/tmp"),
                "fb-audio-",
                PosixFilePermissions.asFileAttribute(PosixFilePermissions.fromString("rwx------")));
        Path path = dir.resolve("in");
        try (var server = ServerSocketChannel.open(StandardProtocolFamily.UNIX)) {
          listener = server;
          server.bind(UnixDomainSocketAddress.of(path));
          server.configureBlocking(false);
          if (stopped) return;
          Process launcher =
              new ProcessBuilder(
                      "/usr/bin/open",
                      "-n",
                      "-W",
                      app.toString(),
                      "--args",
                      path.toString(),
                      track.name,
                      target)
                  .redirectError(ProcessBuilder.Redirect.INHERIT)
                  .start();
          long deadline = System.nanoTime() + 30_000_000_000L;
          while (!stopped && (socket = server.accept()) == null) {
            if (!launcher.isAlive() || System.nanoTime() > deadline)
              throw new IOException("Could not start Flashback Audio. Check macOS permissions.");
            Thread.sleep(25);
          }
          if (stopped) return;
          try (InputStream stream = new BufferedInputStream(Channels.newInputStream(socket))) {
            ByteArrayOutputStream text = new ByteArrayOutputStream();
            int c;
            while ((c = stream.read()) >= 0 && c != 10 && text.size() < 512) text.write(c);
            String header = text.toString(java.nio.charset.StandardCharsets.UTF_8);
            if (!header.equals("PCM" + track.channels))
              throw new IOException(
                  header.isEmpty()
                      ? "No audio received. Check macOS permissions and reopen the selected app."
                      : header);
            started = true;
            message("Recording " + label);
            byte[] packet = new byte[track.bytesPerTick / 5];
            while (!stopped && stream.readNBytes(packet, 0, packet.length) == packet.length)
              track.offer(packet, packet.length);
            if (!stopped) throw new EOFException("Audio helper disconnected");
          }
        }
      } catch (Exception e) {
        if (!stopped) fail(e);
      } finally {
        shutdown();
        if (dir != null)
          try {
            Files.deleteIfExists(dir.resolve("in"));
            Files.deleteIfExists(dir);
          } catch (IOException ignored) {
          }
      }
    }
  }
}
