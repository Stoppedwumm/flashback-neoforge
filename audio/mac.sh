#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
app="build/Flashback Audio.app"
mkdir -p "$app/Contents/MacOS"
cp audio/Info.plist "$app/Contents/"
for arch in arm64 x86_64; do
  xcrun swiftc -parse-as-library -swift-version 5 -O -target "$arch-apple-macos13.0" audio/Capture.swift -o "build/Capture-$arch"
done
xcrun lipo -create build/Capture-arm64 build/Capture-x86_64 -output "$app/Contents/MacOS/Capture"
codesign --force --sign - "$app"
codesign --verify --strict "$app"
cd build
/usr/bin/zip -qr mac-audio.zip "Flashback Audio.app"
