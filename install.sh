#!/bin/bash
# One-step installer: picks a compatible Python, creates venv/, installs the
# dependencies, downloads the default speech model and builds WisperAnk.app.
#
# Usage: ./install.sh               # safe to re-run at any time
#        PYTHON=/path/to/python3 ./install.sh   # force a specific Python
#        ./install.sh --skip-model  # don't pre-download the speech model
set -e
cd "$(dirname "$0")"

SKIP_MODEL=0
[ "$1" = "--skip-model" ] && SKIP_MODEL=1

say()  { printf '\n\033[1m%s\033[0m\n' "$*"; }
fail() { printf '\n\033[31m❌ %s\033[0m\n' "$*" >&2; exit 1; }

# --- 1. Platform ------------------------------------------------------------
[ "$(uname -s)" = "Darwin" ] || fail "WisperAnk only runs on macOS."
ARCH="$(uname -m)"
# Speech-model dependencies (onnxruntime) have no Python 3.14 build for
# Intel Macs, and nothing is published for 3.15 yet.
if [ "$ARCH" = "arm64" ]; then MAX_MINOR=14; else MAX_MINOR=13; fi
MIN_MINOR=10

# --- 2. Find a compatible Python -------------------------------------------
# Prints "ok", "noframework" or "bad" for a candidate interpreter.
check_python() {
    "$1" - "$MIN_MINOR" "$MAX_MINOR" <<'PY' 2>/dev/null || echo bad
import os, sys
lo, hi = int(sys.argv[1]), int(sys.argv[2])
v = sys.version_info
if v.major != 3 or not (lo <= v.minor <= hi):
    print("bad")
elif os.path.exists(os.path.join(sys.base_prefix, "Resources/Python.app")):
    print("ok")
else:
    print("noframework")
PY
}

PY=""
FALLBACK=""
CANDIDATES=()
[ -n "$PYTHON" ] && CANDIDATES+=("$PYTHON")
for minor in $(seq "$MAX_MINOR" -1 "$MIN_MINOR"); do
    for dir in /opt/homebrew/bin /usr/local/bin \
               "/Library/Frameworks/Python.framework/Versions/3.$minor/bin"; do
        CANDIDATES+=("$dir/python3.$minor")
    done
    CANDIDATES+=("python3.$minor")
done
CANDIDATES+=("python3")

for candidate in "${CANDIDATES[@]}"; do
    command -v "$candidate" >/dev/null 2>&1 || continue
    case "$(check_python "$candidate")" in
        ok) PY="$candidate"; break ;;
        noframework) [ -z "$FALLBACK" ] && FALLBACK="$candidate" ;;
    esac
done

if [ -z "$PY" ] && [ -n "$FALLBACK" ]; then
    PY="$FALLBACK"
    echo "⚠️  Using $PY. It isn't a Homebrew/python.org build, so the WisperAnk"
    echo "   app can't be built; you'll run it with ./venv/bin/python dictation.py."
fi
if [ -z "$PY" ]; then
    fail "No compatible Python found (need 3.$MIN_MINOR–3.$MAX_MINOR on this Mac).
   Apple's built-in Python 3.9 is too old. Install one with Homebrew:
     brew install python@3.13
   (no Homebrew? get it from https://brew.sh, or install Python 3.13 from
    https://www.python.org/downloads/macos/), then re-run ./install.sh"
fi
say "✅ Using $("$PY" --version) at $(command -v "$PY")"

# --- 3. Virtual environment -------------------------------------------------
if [ -x venv/bin/python ] && [ "$(check_python venv/bin/python)" != "bad" ]; then
    say "♻️  Reusing existing venv/"
else
    say "📦 Creating virtual environment in venv/"
    rm -rf venv
    "$PY" -m venv venv
fi

say "⬇️  Installing dependencies (a few minutes on first install)"
./venv/bin/python -m pip install --quiet --upgrade pip
./venv/bin/python -m pip install --quiet -r requirements.txt
./venv/bin/python -c "import faster_whisper, sounddevice, pynput, rumps, Quartz" \
    || fail "Dependencies did not install correctly; see the errors above."

# --- 4. Speech model ----------------------------------------------------------
if [ "$SKIP_MODEL" = 0 ]; then
    say "🧠 Downloading the default speech model (base, ~150 MB, one time only)"
    ./venv/bin/python -c "
from faster_whisper import WhisperModel
WhisperModel('base', device='cpu', compute_type='int8')
print('   Model ready.')" || echo "⚠️  Model download failed; it will be retried on first launch."
fi

# --- 5. App bundle --------------------------------------------------------------
say "🔨 Building WisperAnk.app"
./build_app.sh || echo "⚠️  Skipped the app bundle; run with ./venv/bin/python dictation.py"

say "🎉 Installed!"
cat <<'EOF'
Next steps:
  1. Start it:          ./start_dictation.sh
  2. Grant permissions when macOS asks (Microphone, Accessibility,
     Input Monitoring). See README → "Grant permissions".
  3. Click into any text field, hold Option+D, speak, release.

Stop it with ./stop_dictation.sh, or menu bar 🎙️ → Quit.
EOF
