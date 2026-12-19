package com.moulberry.flashback.capture;

import com.moulberry.flashback.Flashback;
import com.moulberry.flashback.sound.FlashbackAudioBuffer;
import com.moulberry.flashback.sound.FlashbackAudioManager;
import java.io.IOException;
import java.nio.*;
import java.nio.file.*;
import javax.sound.sampled.AudioFormat;
import net.minecraft.client.Minecraft;

// Per replay, with one bounded cache per source. Never open a path from replay metadata.
public final class ReplayAudio {
  private final Track mic, app;

  public ReplayAudio(FileSystem zip) {
    Path dir = zip.getPath("/" + PcmTrack.DIR);
    mic = new Track(dir, "mic", 1);
    app = new Track(dir, "app", 2);
  }

  public void invalidate() {
    mic.invalidate();
    app.invalidate();
  }

  public void preview(double tick) {
    if (Flashback.isExporting() || tick < 0) return;
    var cfg = Flashback.getConfig().recording;
    mic.preview(tick, cfg.micVolume);
    app.preview(tick, cfg.appVolume);
  }

  public void mix(FloatBuffer out, int channels, int frames, double from, double to) {
    if (from < 0 || to <= from || frames <= 0) return;
    var cfg = Flashback.getConfig().recording;
    for (int i = 0; i < frames; i++) {
      long frame = (long) ((from + (to - from) * i / frames) * PcmTrack.FRAMES);
      for (int j = 0; j < channels; j++) {
        int at = i * channels + j;
        float captured =
            mic.sample(frame, j, channels, cfg.micVolume)
                + app.sample(frame, j, channels, cfg.appVolume);
        if (captured != 0) out.put(at, Math.clamp(out.get(at) + captured, -1f, 1f));
      }
    }
  }

  private static final class Track {
    final Path dir;
    final String name;
    final int channels;
    int block = -1, volume = -1;
    ShortBuffer pcm;
    FlashbackAudioBuffer preview;

    Track(Path dir, String name, int channels) {
      this.dir = dir;
      this.name = name;
      this.channels = channels;
    }

    void select(int next) {
      if (block == next) return;
      block = next;
      pcm = null;
      preview = null;
      try {
        byte[] data = PcmTrack.load(dir.resolve(name + "-" + block + ".wav"), channels);
        if (data != null)
          pcm = ByteBuffer.wrap(data).order(ByteOrder.LITTLE_ENDIAN).asShortBuffer();
      } catch (IOException | RuntimeException e) {
        Flashback.LOGGER.warn("Skipping damaged audio block {} {}", name, block, e);
      }
    }

    void invalidate() {
      if (preview != null) preview.invalidate(true);
      preview = null;
    }

    void preview(double tick, int gain) {
      if (gain <= 0) return;
      select((int) (tick / PcmTrack.TICKS));
      if (pcm == null) return;
      if (preview == null || volume != gain) {
        volume = gain;
        var raw = ByteBuffer.allocateDirect(pcm.limit() * 2).order(ByteOrder.nativeOrder());
        for (int i = 0; i < pcm.limit(); i++)
          raw.putShort((short) (pcm.get(i) * Math.min(100, gain) / 100));
        raw.flip();
        preview =
            new FlashbackAudioBuffer(
                PcmTrack.RATE,
                new byte[pcm.limit() / channels],
                raw,
                new AudioFormat(PcmTrack.RATE, 16, channels, true, false));
      }
      Minecraft mc = Minecraft.getInstance();
      int start = block * PcmTrack.TICKS;
      float seconds = (float) ((tick - start) / 20);
      if (mc.level != null && seconds < preview.durationInSeconds())
        FlashbackAudioManager.playAt(
            mc.getSoundManager().soundEngine,
            preview,
            start,
            seconds,
            mc.level.tickRateManager().tickrate() / 20f);
    }

    float sample(long frame, int channel, int outputChannels, int gain) {
      if (gain <= 0) return 0;
      int span = PcmTrack.FRAMES * PcmTrack.TICKS;
      select((int) (frame / span));
      int idx = (int) (frame % span) * channels;
      if (pcm == null || idx >= pcm.limit()) return 0;
      float value =
          channels == 2 && outputChannels == 1
              ? (pcm.get(idx) + pcm.get(idx + 1)) * 0.5f
              : pcm.get(idx + channel % channels);
      return value * Math.min(gain, 100) / 3276800f;
    }
  }
}
