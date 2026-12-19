package com.moulberry.flashback.capture;

import java.io.*;
import java.nio.*;
import java.nio.file.*;
import java.util.zip.*;

// Exactly 2400 frames per committed replay tick. Independent 10 s WAVs
// bound memory use and let a seek decode only the requested block.
public final class PcmTrack {
  public static final int RATE = 48000, FRAMES = 2400, TICKS = 200;
  static final String DIR = "flashback_audio";
  final int channels, bytesPerTick;
  final String name;
  private final byte[] ring;
  private int head, size;
  private boolean active;
  private final ByteArrayOutputStream block = new ByteArrayOutputStream();
  private int blockNumber;

  PcmTrack(String name, int channels) {
    this.name = name;
    this.channels = channels;
    bytesPerTick = FRAMES * channels * 2;
    ring = new byte[bytesPerTick * 5];
  }

  synchronized void active(boolean value) {
    if (!value) head = size = 0;
    active = value;
  }

  synchronized void offer(byte[] data, int length) {
    if (!active) return;
    // Bound latency if the server or render thread stalls.
    int dropped = Math.max(0, size + length - ring.length);
    head = (head + dropped) % ring.length;
    size -= dropped;
    int offset = (head + size) % ring.length;
    int first = Math.min(length, ring.length - offset);
    System.arraycopy(data, 0, ring, offset, first);
    System.arraycopy(data, first, ring, 0, length - first);
    size += length;
  }

  synchronized byte[] tick() {
    byte[] result = new byte[bytesPerTick];
    int n = Math.min(size, bytesPerTick);
    int first = Math.min(n, ring.length - head);
    System.arraycopy(ring, head, result, 0, first);
    System.arraycopy(ring, 0, result, first, n - first);
    head = (head + n) % ring.length;
    size -= n;
    return result;
  }

  // Only the replay writer thread touches block and blockNumber.
  void append(Path folder, byte[] data) throws IOException {
    block.write(data);
    if (block.size() == TICKS * bytesPerTick) flush(folder);
  }

  void flush(Path folder) throws IOException {
    int n = block.size();
    if (n == 0) return;
    Path dir = Files.createDirectories(folder.resolve(DIR));
    Path path = dir.resolve(name + "-" + blockNumber + ".wav");
    try (OutputStream out = new BufferedOutputStream(Files.newOutputStream(path))) {
      out.write(header(channels, n));
      block.writeTo(out);
    }
    blockNumber++;
    block.reset();
  }

  static byte[] header(int channels, int length) {
    ByteBuffer b = ByteBuffer.allocate(44).order(ByteOrder.LITTLE_ENDIAN);
    b.putInt(0x46464952).putInt(length + 36).putInt(0x45564157).putInt(0x20746d66);
    b.putInt(16).putShort((short) 1).putShort((short) channels).putInt(RATE);
    b.putInt(RATE * channels * 2).putShort((short) (channels * 2)).putShort((short) 16);
    return b.putInt(0x61746164).putInt(length).array();
  }

  static byte[] load(Path file, int channels) throws IOException {
    if (!Files.isRegularFile(file)) return null;
    int limit = TICKS * FRAMES * channels * 2;
    try (InputStream in = Files.newInputStream(file)) {
      byte[] hdr = in.readNBytes(44);
      if (hdr.length != 44) throw new IOException("Short WAV header");
      int length = ByteBuffer.wrap(hdr).order(ByteOrder.LITTLE_ENDIAN).getInt(40);
      if (length < 0
          || length > limit
          || length % (2 * channels) != 0
          || !java.util.Arrays.equals(hdr, header(channels, length)))
        throw new IOException("Invalid capture WAV");
      byte[] data = in.readNBytes(length);
      if (data.length != length) throw new IOException("Incomplete capture WAV");
      return data;
    }
  }

  public static void archive(Path folder, ZipOutputStream zip) throws IOException {
    Path dir = folder.resolve(DIR);
    if (!Files.isDirectory(dir, LinkOption.NOFOLLOW_LINKS)) return;
    try (var files = Files.newDirectoryStream(dir)) {
      for (Path path : files) {
        String n = path.getFileName().toString();
        if (!n.matches("(mic|app)-[0-9]+[.]wav")
            || !Files.isRegularFile(path, LinkOption.NOFOLLOW_LINKS)) continue;
        zip.putNextEntry(new ZipEntry(DIR + "/" + n));
        Files.copy(path, zip);
        zip.closeEntry();
      }
    }
  }
}
