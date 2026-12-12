import AVFoundation
import Foundation

let engine = AVAudioEngine()
let input = engine.inputNode
let format = input.inputFormat(forBus: 0)

var header = Data("EVE1".utf8)
var rate = UInt32(format.sampleRate).littleEndian
withUnsafeBytes(of: &rate) { header.append(contentsOf: $0) }
FileHandle.standardOutput.write(header)

input.installTap(onBus: 0, bufferSize: 1024, format: format) { buffer, _ in
  guard let channel = buffer.floatChannelData?[0] else { return }
  let count = Int(buffer.frameLength)
  var data = Data(count: count * MemoryLayout<Float>.size)
  data.withUnsafeMutableBytes { raw in
    let dst = raw.bindMemory(to: Float.self)
    for i in 0..<count {
      dst[i] = channel[i]
    }
  }
  FileHandle.standardOutput.write(data)
}

do {
  try engine.start()
} catch {
  fputs("Mac mic start failed: \(error)\n", stderr)
  exit(2)
}

signal(SIGTERM) { _ in
  exit(0)
}
signal(SIGINT) { _ in
  exit(0)
}

RunLoop.main.run()
