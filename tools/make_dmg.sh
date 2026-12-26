#!/bin/bash
# Builds Masri-AI-Studio.dmg from the committed files. Needs a Mac.
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p "$work/disk/App files"
git archive HEAD | tar -x -C "$work/disk/App files"
mv "$work/disk/App files/Install Masri AI Studio.command" "$work/disk/"
cp assets-mac/read-me-first.txt "$work/disk/Read me first.txt"
rm -f Masri-AI-Studio.dmg
hdiutil create -quiet -volname "Masri AI Studio" -srcfolder "$work/disk" -fs HFS+ -format UDZO Masri-AI-Studio.dmg
hdiutil verify -quiet Masri-AI-Studio.dmg
echo "Built Masri-AI-Studio.dmg"
