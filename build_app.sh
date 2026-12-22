#!/bin/bash
# Builds WisperAnk.app (in ~/Applications, or updates the copy in
# /Applications if there is one, so it shows up in Spotlight and Launchpad): a copy of the venv's Python inside an app bundle, so macOS
# shows "WisperAnk" in the Dock and in its permission prompts.
#
# Usage: ./build_app.sh
#        WISPERANK_APP_DIR=/some/dir ./build_app.sh   # build elsewhere
#
# The bundle runs this folder's code from where it is now; run this again
# if you move the folder. Re-running is cheap and safe: an unchanged app is
# left untouched, so the permissions macOS granted it stay valid.
set -e
cd "$(dirname "$0")"
REPO="$PWD"

BUNDLE_ID=local.wisperank

# True if $1 is a WisperAnk.app (any version) built by this script.
is_wisperank() {
    [ -d "$1" ] && [ "$(/usr/libexec/PlistBuddy -c 'Print :CFBundleIdentifier' \
        "$1/Contents/Info.plist" 2>/dev/null)" = "$BUNDLE_ID" ]
}

# All copies share one identity, so macOS's permissions apply to them all and
# Spotlight may open any of them. Keep exactly one: update a copy already in
# /Applications in place, otherwise use ~/Applications.
if [ -n "$WISPERANK_APP_DIR" ]; then
    APP_DIR="$WISPERANK_APP_DIR"
elif is_wisperank /Applications/WisperAnk.app && [ -w /Applications ]; then
    APP_DIR=/Applications
else
    APP_DIR="$HOME/Applications"
fi
APP="$APP_DIR/WisperAnk.app"

remove_other_copies() {
    [ -n "$WISPERANK_APP_DIR" ] && return 0
    local other
    for other in "$REPO/WisperAnk.app" /Applications/WisperAnk.app "$HOME/Applications/WisperAnk.app"; do
        [ "$other" = "$APP" ] && continue
        is_wisperank "$other" || continue
        if rm -rf "$other" 2>/dev/null && [ ! -e "$other" ]; then
            echo "   Removed an older copy at $other"
        else
            echo "⚠️  Please delete the older copy at $other (drag it to the Bin);" >&2
            echo "   macOS may open it instead of $APP." >&2
        fi
    done
}

if [ ! -x venv/bin/python ]; then
    echo "❌ No virtualenv at venv/. Run ./install.sh first." >&2
    exit 1
fi

# A "framework" Python (Homebrew or python.org) ships a Python.app whose
# binary we copy into the bundle. pyenv, uv, conda and Apple's Command Line
# Tools Python don't have one.
REAL_PY="$(./venv/bin/python -c 'import sys; print(sys.base_prefix)')/Resources/Python.app/Contents/MacOS/Python"
if [ ! -x "$REAL_PY" ]; then
    echo "❌ venv/ was not created from a Homebrew or python.org Python, so the" >&2
    echo "   WisperAnk app can't be built. You can still run it directly with:" >&2
    echo "     ./venv/bin/python dictation.py" >&2
    echo "   or recreate the venv with Homebrew Python (see README → Installation)." >&2
    exit 1
fi
SITE_PACKAGES="$(./venv/bin/python -c 'import site; print(site.getsitepackages()[0])')"

BUILD="$(mktemp -d)/WisperAnk.app"
trap 'rm -rf "$(dirname "$BUILD")"' EXIT
mkdir -p "$BUILD/Contents/MacOS" "$BUILD/Contents/Resources"
cp "$REAL_PY" "$BUILD/Contents/MacOS/python-real"

# Homebrew links Python.app against a versioned folder (Cellar/python@3.14/
# 3.14.7/...) that `brew upgrade` deletes. Point it at Homebrew's stable
# opt/ link instead, so Python patch updates neither break the app nor
# change it (which would make macOS forget its permissions).
LIB="$(otool -L "$BUILD/Contents/MacOS/python-real" | awk '/Python.framework/ {print $1; exit}')"
case "$LIB" in
    */Cellar/*)
        STABLE="$(echo "$LIB" | sed -E 's#/Cellar/([^/]+)/[^/]+/#/opt/\1/#')"
        if [ -e "$STABLE" ] && command -v install_name_tool >/dev/null 2>&1; then
            install_name_tool -change "$LIB" "$STABLE" "$BUILD/Contents/MacOS/python-real" 2>/dev/null
            codesign --force --sign - "$BUILD/Contents/MacOS/python-real" >/dev/null 2>&1
        fi
        ;;
esac

# Launcher: the bundle's main executable. exec keeps the process inside the
# bundle, so macOS names it (and its permissions) after the bundle.
cat > "$BUILD/Contents/MacOS/WisperAnk" <<LAUNCH
#!/bin/bash
cd "$REPO" || exit 1
# Keep the log from growing forever: start a new one past 5 MB.
if [ -f dictation.log ] && [ "\$(stat -f%z dictation.log)" -gt 5000000 ]; then
    mv -f dictation.log dictation.log.1
fi
export PYTHONPATH="$SITE_PACKAGES:$REPO"
PY="\$(dirname "\$0")/python-real"
if ! "\$PY" -c "" 2>/dev/null; then
    echo "❌ \$(date): WisperAnk's Python was removed or updated; run the installer again." >> dictation.log
    osascript -e 'display alert "WisperAnk needs a quick repair" message "The Python it uses was updated or removed. Run the WisperAnk install command again (see the README) to fix it."' >/dev/null 2>&1
    exit 1
fi
exec "\$PY" -u dictation.py "\$@" >> dictation.log 2>&1
LAUNCH
chmod +x "$BUILD/Contents/MacOS/WisperAnk"

# Icon: render the same emoji the Dock uses into an .icns.
ICONSET="$(dirname "$BUILD")/WisperAnk.iconset"
mkdir "$ICONSET"
./venv/bin/python -c "
from whisper_dictation.app_identity import render_icon_png
render_icon_png('$ICONSET/big.png')"
for s in 16 32 128 256 512; do
    sips -z $s $s "$ICONSET/big.png" --out "$ICONSET/icon_${s}x${s}.png" >/dev/null
    sips -z $((s*2)) $((s*2)) "$ICONSET/big.png" --out "$ICONSET/icon_${s}x${s}@2x.png" >/dev/null
done
rm "$ICONSET/big.png"
iconutil -c icns "$ICONSET" -o "$BUILD/Contents/Resources/WisperAnk.icns"

cat > "$BUILD/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>WisperAnk</string>
  <key>CFBundleDisplayName</key><string>WisperAnk</string>
  <key>CFBundleIdentifier</key><string>$BUNDLE_ID</string>
  <key>CFBundleExecutable</key><string>WisperAnk</string>
  <key>CFBundleIconFile</key><string>WisperAnk</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>1.0</string>
  <key>LSMinimumSystemVersion</key><string>13.0</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>NSMicrophoneUsageDescription</key><string>WisperAnk listens while you hold the hotkey and turns your speech into text, entirely on this Mac.</string>
</dict></plist>
PLIST

codesign --force --deep --sign - "$BUILD" >/dev/null 2>&1 || true

# Identical inputs give an identical signed app, so keep the installed one
# as-is: replacing it would change nothing but could disturb its permissions.
cdhash() { codesign -dvvv "$1" 2>&1 | sed -n 's/^CDHash=//p'; }
if [ -d "$APP" ] && [ -n "$(cdhash "$BUILD")" ] && [ "$(cdhash "$BUILD")" = "$(cdhash "$APP")" ] \
        && diff -rq "$BUILD" "$APP" >/dev/null 2>&1; then
    echo "✅ $APP is up to date"
    remove_other_copies
    exit 0
fi

mkdir -p "$APP_DIR"
rm -rf "$APP"
cp -R "$BUILD" "$APP"
echo "✅ Built $APP"
remove_other_copies

# macOS ties permissions to the exact build. Grants made for an older build
# no longer match and would show as "on" while not working, so clear them;
# the app asks again on its next launch.
for service in Microphone ListenEvent Accessibility; do
    tccutil reset "$service" "$BUNDLE_ID" >/dev/null 2>&1 || true
done
echo "   macOS will ask for WisperAnk's permissions on its next launch."
