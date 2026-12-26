#!/bin/bash
# Installs or updates Masri AI Studio on an Apple Silicon Mac. Nothing needs an administrator password.
# Everything goes in ~/Library/Application Support/MasriAIStudio/program, plus an icon in ~/Applications.
# Projects, voices and videos are never touched.
{
set -u
REPO="${MASRI_REPO:-sherifalnimr/masri-ai-studio}"
DATA="${MASRI_DATA_DIR:-$HOME/Library/Application Support/MasriAIStudio}"
PROGRAM="$DATA/program"
APP="${MASRI_APPLICATIONS:-$HOME/Applications}/Masri AI Studio.app"
UV_URL="https://files.pythonhosted.org/packages/4f/b6/53273f03693939d28b735d44d37dadd578187efefab8f91e1b3fdfb5dbfe/uv-0.14.0-py3-none-macosx_11_0_arm64.whl"
UV_SHA="facb765f1064d5831935155ff350e181a691aeb57671edac3df03e4fc19c43ee"

fail() { echo; echo "Stopped: $1"; exit 1; }
step() { echo; echo "== $1"; }

[ "$(uname -s)" = "Darwin" ] || fail "This installer is for Macs."
[ "$(sysctl -n hw.optional.arm64 2>/dev/null)" = "1" ] || fail "A Mac with an Apple chip (M1 or newer) is needed."
[ "$(sw_vers -productVersion | cut -d. -f1)" -ge 14 ] || fail "macOS 14 or newer is needed."
mkdir -p "$PROGRAM" || fail "Could not create $PROGRAM"
if [ ! -f "$PROGRAM/ready" ]; then
  free=$(df -k "$PROGRAM" | awk 'NR==2 {print int($4/1048576)}')
  [ "$free" -ge 8 ] || fail "8 GB of free disk space is needed. You have $free GB."
fi
work=$(mktemp -d) || fail "Could not create a temporary folder."
trap 'rm -rf "$work"' EXIT

here=$(cd "$(dirname "${BASH_SOURCE[0]:-/nowhere/x}")" 2>/dev/null && pwd)
if [ -z "$here" ] || [ ! -f "$here/masri/ui/main_window.py" ]; then
  step "Downloading Masri AI Studio"
  curl -fL --retry 3 -o "$work/code.tar.gz" "https://github.com/$REPO/archive/refs/heads/main.tar.gz" || fail "The download failed. Check the internet connection."
  mkdir "$work/code" && tar -xzf "$work/code.tar.gz" -C "$work/code" --strip-components 1 || fail "The download was damaged."
  here="$work/code"
fi

step "1 of 4: preparing Python (kept separate from any Python you have)"
export UV_CACHE_DIR="$work/cache" UV_PYTHON_INSTALL_DIR="$PROGRAM/python" UV_NO_CONFIG=1
if [ ! -x "$PROGRAM/uv" ] || [ "$(cat "$PROGRAM/uv.sha" 2>/dev/null)" != "$UV_SHA" ]; then
  curl -fL --retry 3 -o "$work/uv.zip" "$UV_URL" || fail "The download failed. Check the internet connection."
  [ "$(shasum -a 256 "$work/uv.zip" | cut -d' ' -f1)" = "$UV_SHA" ] || fail "The Python installer was damaged. Try again."
  unzip -qo "$work/uv.zip" -d "$work/uv" || fail "The Python installer could not be opened."
  install -m 755 "$work/uv"/uv-*.data/scripts/uv "$PROGRAM/uv" && echo "$UV_SHA" > "$PROGRAM/uv.sha" || fail "Could not save the Python installer."
fi
PY="$PROGRAM/env/bin/python"
if [ ! -x "$PY" ]; then
  "$PROGRAM/uv" venv --quiet --clear --python 3.11 --managed-python "$PROGRAM/env" || fail "Python could not be installed."
fi

step "2 of 4: installing the libraries"
"$PROGRAM/uv" pip sync --python "$PY" --require-hashes --only-binary :all: "$here/requirements-mac.lock" || fail "The libraries could not be installed. Run the installer again to continue."

step "3 of 4: copying the app"
rm -rf "$PROGRAM/app.new" && mkdir "$PROGRAM/app.new" || fail "Could not write to $PROGRAM"
for item in app.py masri assets-mac requirements.txt requirements-pictures.txt LICENSE NOTICE.md README.md; do
  cp -R "$here/$item" "$PROGRAM/app.new/" || fail "A file is missing: $item"
done
rm -rf "$PROGRAM/app" && mv "$PROGRAM/app.new" "$PROGRAM/app" || fail "Could not write to $PROGRAM"
install -m 755 "$here/assets-mac/start.command" "$PROGRAM/Masri AI Studio.command" || fail "Could not write to $PROGRAM"
rm -rf "$APP" && mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources" || fail "Could not write to the Applications folder."
cp "$here/assets-mac/Info.plist" "$APP/Contents/" && cp "$here/assets-mac/icon.icns" "$APP/Contents/Resources/" || fail "Could not create the app icon."
printf '#!/bin/bash\nexec /usr/bin/open -a Terminal %q\n' "$PROGRAM/Masri AI Studio.command" > "$APP/Contents/MacOS/start"
chmod 755 "$APP/Contents/MacOS/start"

if [ "${MASRI_SKIP_VOICE:-}" != "1" ]; then
  step "4 of 4: downloading the Egyptian voices (about 3.2 GB, only once)"
  (cd "$PROGRAM/app" && HF_HUB_DISABLE_TELEMETRY=1 "$PY" -m masri.voice.download) || fail "The voices could not be downloaded. Run the installer again to continue from here."
fi
touch "$PROGRAM/ready"
echo
echo "Done. Open Masri AI Studio from the Applications folder inside your home folder, or from Spotlight."
exit 0
}
