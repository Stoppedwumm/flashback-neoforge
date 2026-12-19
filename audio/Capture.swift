import Foundation
import AVFoundation
import ScreenCaptureKit
import Darwin

// One app instance per track. Only the launching client owns the socket directory.
final class Pipe {
    let fd = socket(AF_UNIX, SOCK_STREAM, 0)
    init(_ path: String) {
        var address = sockaddr_un()
        address.sun_family = sa_family_t(AF_UNIX)
        let size = MemoryLayout<sockaddr_un>.size
        address.sun_len = UInt8(size)
        guard fd >= 0, path.utf8.count < MemoryLayout.size(ofValue: address.sun_path) else { exit(2) }
        withUnsafeMutableBytes(of: &address.sun_path) { dest in
            dest.copyBytes(from: path.utf8CString.map { UInt8(bitPattern: $0) })
        }
        let status = withUnsafePointer(to: &address) {
            $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { Darwin.connect(fd, $0, socklen_t(size)) }
        }
        guard status == 0 else { exit(3) }
        DispatchQueue.global().async { [self] in
            var byte: UInt8 = 0
            _ = Darwin.read(fd, &byte, 1)
            exit(0)
        }
    }
    func write(_ bytes: UnsafeRawPointer, _ length: Int) {
        var offset = 0
        while offset < length {
            let n = Darwin.write(fd, bytes.advanced(by: offset), length - offset)
            if n <= 0 { exit(0) }
            offset += n
        }
    }
    func line(_ value: String) {
        Data((value + "\n").utf8).withUnsafeBytes { write($0.baseAddress!, $0.count) }
    }
}

// Convert the native mic format and non-interleaved ScreenCaptureKit audio
// to signed little-endian 48 kHz PCM. Keep resampling state between callbacks.
final class Sink: NSObject, SCStreamOutput, SCStreamDelegate {
    let pipe: Pipe
    let format: AVAudioFormat
    var converter: AVAudioConverter?
    var sentHeader = false
    init(_ pipe: Pipe, channels: AVAudioChannelCount) {
        self.pipe = pipe
        self.format = AVAudioFormat(commonFormat: .pcmFormatInt16, sampleRate: 48000,
                                    channels: channels, interleaved: true)!
    }
    func consume(_ input: AVAudioPCMBuffer) {
        if converter?.inputFormat != input.format {
            converter = AVAudioConverter(from: input.format, to: format)
        }
        let capacity = AVAudioFrameCount(ceil(Double(input.frameLength) * 48000 / input.format.sampleRate)) + 128
        guard let converter = converter,
              let out = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: capacity) else { exit(5) }
        var used = false
        var error: NSError?
        let status = converter.convert(to: out, error: &error) { _, flag in
            if used { flag.pointee = .noDataNow; return nil }
            used = true
            flag.pointee = .haveData
            return input
        }
        if status == .error { exit(6) }
        if out.frameLength > 0, let data = out.audioBufferList.pointee.mBuffers.mData {
            if !sentHeader {
                pipe.line("PCM\(format.channelCount)")
                sentHeader = true
            }
            pipe.write(data, Int(out.frameLength) * Int(format.channelCount) * 2)
        }
    }
    func stream(_ stream: SCStream, didOutputSampleBuffer sample: CMSampleBuffer, of type: SCStreamOutputType) {
        guard type == .audio, sample.isValid, sample.numSamples > 0,
              let desc = sample.formatDescription,
              let asbd = CMAudioFormatDescriptionGetStreamBasicDescription(desc),
              let fmt = AVAudioFormat(streamDescription: asbd),
              let input = AVAudioPCMBuffer(pcmFormat: fmt, frameCapacity: AVAudioFrameCount(sample.numSamples)) else { return }
        input.frameLength = input.frameCapacity
        guard CMSampleBufferCopyPCMDataIntoAudioBufferList(sample, at: 0, frameCount: Int32(sample.numSamples),
                                                         into: input.mutableAudioBufferList) == noErr else { exit(7) }
        consume(input)
    }
    func stream(_ stream: SCStream, didStopWithError error: Error) { exit(8) }
}

@main struct Capture {
    static func main() async {
        signal(SIGPIPE, SIG_IGN)
        let args = CommandLine.arguments
        guard args.count == 4 else { exit(1) }
        let pipe = Pipe(args[1])
        let mic = args[2] == "mic"
        let sink = Sink(pipe, channels: mic ? 1 : 2)
        let queue = DispatchQueue(label: "flashback.audio")
        do {
            if mic {
                guard await AVCaptureDevice.requestAccess(for: .audio) else {
                    pipe.line("Microphone permission denied"); return
                }
                let engine = AVAudioEngine()
                let node = engine.inputNode
                let fmt = node.outputFormat(forBus: 0)
                guard fmt.channelCount > 0 && fmt.sampleRate > 0 else {
                    pipe.line("No microphone available"); return
                }
                node.installTap(onBus: 0, bufferSize: 1024, format: fmt) { buffer, _ in
                    sink.consume(buffer)
                }
                try engine.start()
                while engine.isRunning { try await Task.sleep(nanoseconds: 500_000_000) }
            } else {
                let content = try await SCShareableContent.excludingDesktopWindows(true, onScreenWindowsOnly: false)
                let name = args[3].trimmingCharacters(in: .whitespacesAndNewlines)
                let apps = content.applications.filter {
                    $0.applicationName.caseInsensitiveCompare(name) == .orderedSame ||
                    $0.bundleIdentifier.caseInsensitiveCompare(name) == .orderedSame
                }
                guard !name.isEmpty, !apps.isEmpty, let display = content.displays.first else {
                    pipe.line("Open the selected app first or check its name"); return
                }
                let filter = SCContentFilter(display: display, including: apps, exceptingWindows: [])
                let config = SCStreamConfiguration()
                config.capturesAudio = true
                config.sampleRate = 48000
                config.channelCount = 2
                config.width = 2
                config.height = 2
                config.minimumFrameInterval = CMTime(value: 1, timescale: 1)
                let stream = SCStream(filter: filter, configuration: config, delegate: sink)
                try stream.addStreamOutput(sink, type: .audio, sampleHandlerQueue: queue)
                try await stream.startCapture()
                while true {
                    try await Task.sleep(nanoseconds: 1_000_000_000)
                    withExtendedLifetime(stream) {}
                }
            }
        } catch {
            if !sink.sentHeader { pipe.line(String(error.localizedDescription.prefix(180))) }
            exit(9)
        }
    }
}
