"""Exercise the actual resampler and private audio socket without accessing hardware."""
import pathlib, socket, struct, subprocess, tempfile
here = pathlib.Path(__file__).resolve().parent
code = (here / 'Capture.swift').read_text().split('@main struct Capture')[0] + r'''
let pipe = Pipe(CommandLine.arguments[1])
let channels = UInt32(CommandLine.arguments[2])!
let sink = Sink(pipe, channels: channels)
let format = AVAudioFormat(standardFormatWithSampleRate: 44100, channels: channels)!
let buf = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: 4410)!
buf.frameLength = 4410
for channel in 0..<Int(channels) {
    for i in 0..<4410 { buf.floatChannelData![channel][i] = channel == 0 ? 0.25 : -0.5 }
}
for _ in 0..<10 { sink.consume(buf) }
'''
with tempfile.TemporaryDirectory(dir='/tmp') as tmp:
    path = pathlib.Path(tmp)
    (path/'main.swift').write_text(code)
    subprocess.run(['xcrun','swiftc','-swift-version','5','-target',
        __import__('platform').machine+'-apple-macos13.0','main.swift','-o','test'],cwd=tmp,check=True)
    with socket.socket(socket.AF_UNIX) as s:
        address = str(path/'pcm')
        s.bind(address)
        s.listen(1)
        s.settimeout(15)
        for channels in (1,2):
            with subprocess.Popen([str(path/'test'),address,str(channels)]) as proc:
                conn,_ = s.accept()
                with conn:
                    conn.settimeout(10)
                    data = conn.makefile('rb').read()
                assert proc.wait(timeout=5) == 0
                assert data[:5] == f'PCM{channels}\n'.encode()
                frames = (len(data)-5)//(2*channels)
                assert 47000 < frames <= 48100, frames
                samples = struct.unpack_from('<'+'h'*channels,data,5+channels*2000)
                assert abs(samples[0]-8192)<10 and (channels==1 or abs(samples[1]+16384)<10), samples
                print('Passed', channels, 'channel(s)', frames, 'frames', samples)
