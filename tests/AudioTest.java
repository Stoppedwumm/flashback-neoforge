package com.moulberry.flashback.capture;

import java.nio.*;
import java.nio.file.*;
import java.util.Arrays;
import java.util.zip.*;
import javax.sound.sampled.AudioSystem;

public class AudioTest {
  public static void main(String[] args) throws Exception {
    Path dir = Path.of(args[0]);
    PcmTrack mic = new PcmTrack("mic", 1);
    PcmTrack app = new PcmTrack("app", 2);
    byte[] mono = new byte[mic.bytesPerTick], stereo = new byte[app.bytesPerTick];
    ByteBuffer.wrap(mono).order(ByteOrder.LITTLE_ENDIAN).asShortBuffer().put(0, (short) 8192);
    ByteBuffer.wrap(stereo)
        .order(ByteOrder.LITTLE_ENDIAN)
        .asShortBuffer()
        .put(0, (short) 16384)
        .put(1, (short) -16384);
    mic.active(true);
    mic.offer(mono, mono.length);
    mic.active(false);
    mic.offer(mono, mono.length);
    mic.active(true);
    assert Arrays.equals(mic.tick(), new byte[mono.length]);
    for (int tick = 0; tick < 201; tick++) {
      mic.offer(mono, mono.length);
      mic.append(dir, mic.tick());
      app.append(dir, stereo);
    }
    mic.flush(dir);
    app.flush(dir);
    Path zip = dir.resolve("test.zip");
    try (ZipOutputStream out = new ZipOutputStream(Files.newOutputStream(zip))) {
      PcmTrack.archive(dir, out);
    }
    try (FileSystem fs = FileSystems.newFileSystem(zip)) {
      Path track = fs.getPath("/flashback_audio/app-0.wav");
      assert PcmTrack.load(track, 2).length == 200 * stereo.length;
      assert Arrays.equals(PcmTrack.load(fs.getPath("/flashback_audio/mic-1.wav"), 1), mono);
      try (var wave =
          AudioSystem.getAudioInputStream(dir.resolve("flashback_audio/app-0.wav").toFile())) {
        assert wave.getFrameLength() == 480000 && wave.getFormat().getChannels() == 2;
      }
      ReplayAudio replay = new ReplayAudio(fs);
      FloatBuffer out = FloatBuffer.allocate(4);
      replay.mix(out, 2, 2, 199, 201);
      assert out.position() == 0 && out.get(0) == 0.75f && out.get(1) == -0.25f;
      assert out.get(2) == 0.75f && out.get(3) == -0.25f;
      out = FloatBuffer.allocate(1);
      replay.mix(out, 1, 1, 0, 1);
      assert out.get(0) == 0.25f;
      replay.mix(out, 1, 1, 1, 1);
      assert out.get(0) == 0.25f;
      replay.mix(out, 1, 1, 300, 301);
      assert out.get(0) == 0.25f;
    }
    System.out.println("Audio capture, pause, ZIP, WAV, seek and export mix checks passed");
  }
}
