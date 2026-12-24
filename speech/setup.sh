#!/usr/bin/env bash
# Downloads TinyASR (GPL-3.0), the CAM++ voice model (Apache-2.0) and the pyannote
# overlap model (MIT) at fixed versions, checks them and builds the library. Needs: cargo (Rust), ffmpeg. About 100 MB.
set -euo pipefail
cd "$(dirname "$0")"
VERSION=39021c5372df3d311c9968583c60331e03ab097b
SHERPA=https://github.com/k2-fsa/sherpa-onnx/releases/download
VOICE_URL=$SHERPA/speaker-recongition-models/3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx
VOICE_SUM=53cab20ba8f2eb2f6e2d89ecc18e88ef3222169b61b4419cbc13666744a4574b
OVERLAP=sherpa-onnx-pyannote-segmentation-3-0
OVERLAP_SUM=24615ee884c897d9d2ba09bb4d30da6bb1b15e685065962db5b02e76e4996488
for tool in cargo ffmpeg curl; do
  command -v "$tool" >/dev/null || { echo "$tool is not installed" >&2; exit 1; }
done
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
sed 's/^[0-9a-f]*  //' engine.sha256 | xargs -P 8 -I{} \
  curl -sfL --retry 3 --create-dirs -o "$work/{}" "https://raw.githubusercontent.com/dkaraush/tinyasr/$VERSION/{}"
(cd "$work" && shasum -a 256 -c --quiet) < engine.sha256
curl -sfL --retry 3 -o "$work/voice.onnx" "$VOICE_URL"
echo "$VOICE_SUM  $work/voice.onnx" | shasum -a 256 -c --quiet
curl -sfL --retry 3 -o "$work/overlap.tar.bz2" "$SHERPA/speaker-segmentation-models/$OVERLAP.tar.bz2"
echo "$OVERLAP_SUM  $work/overlap.tar.bz2" | shasum -a 256 -c --quiet
tar xjf "$work/overlap.tar.bz2" -C "$work" "$OVERLAP/model.onnx"
(cd "$work" && cargo rustc --release --features c-api --crate-type cdylib)
mkdir -p engine/models
cp "$work"/target/release/libtinyasr.{dylib,so} engine/ 2>/dev/null || true
cp "$work/LICENSE" "$work/voice.onnx" engine/
cp "$work/$OVERLAP/model.onnx" engine/overlap.onnx
for model in "$work"/models/*.gz; do gunzip -c "$model" > "engine/models/$(basename "$model" .gz)"; done
ls engine engine/models
