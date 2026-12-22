#!/bin/bash
# One-step installer: picks a compatible Python, creates venv/, installs the
# dependencies, downloads the default speech model, builds WisperAnk.app and
# starts it.
#
# From GitHub (downloads WisperAnk to ~/.wisperank first):
#   curl -fsSL https://raw.githubusercontent.com/a2ankitrai/whisper-ank/master/install.sh | bash
# From a downloaded copy:
#   ./install.sh                # safe to re-run at any time (also updates)
#   ./install.sh --skip-model   # don't pre-download the speech model
#   ./install.sh --no-start     # don't start WisperAnk at the end
#   PYTHON=/path/to/python3 ./install.sh   # force a specific Python
set -e

REPO_URL="https://github.com/a2ankitrai/whisper-ank"
BRANCH="${WISPERANK_BRANCH:-master}"
HOME_DIR="${WISPERANK_HOME:-$HOME/.wisperank}"

say()  { printf '\n\033[1m%s\033[0m\n' "$*"; }
fail() { printf '\n\033[31m❌ %s\033[0m\n' "$*" >&2; exit 1; }

[ "$(uname -s)" = "Darwin" ] || fail "WisperAnk only runs on macOS."

# --- 0. Download (when run via curl | bash) ----------------------------------
SELF_DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd)"
if [ ! -f "$SELF_DIR/dictation.py" ] || [ ! -d "$SELF_DIR/whisper_dictation" ]; then
    say "⬇️  Downloading WisperAnk to $HOME_DIR"
    # Use git only if the developer tools are installed: on a fresh Mac,
    # calling git pops up an "install developer tools" dialog instead.
    HAVE_GIT=0
    xcode-select -p >/dev/null 2>&1 && command -v git >/dev/null 2>&1 && HAVE_GIT=1
    if [ "$HAVE_GIT" = 1 ] && [ -d "$HOME_DIR/.git" ]; then
        git -C "$HOME_DIR" pull --ff-only --quiet
    elif [ "$HAVE_GIT" = 1 ] && [ ! -e "$HOME_DIR" ]; then
        git clone --quiet --branch "$BRANCH" "$REPO_URL.git" "$HOME_DIR"
    else
        # No developer tools, or an earlier download without git: refresh
        # the files in place (venv/ and the log are kept).
        mkdir -p "$HOME_DIR"
        curl -fsSL "$REPO_URL/archive/refs/heads/$BRANCH.tar.gz" \
            | tar -xz --strip-components=1 -C "$HOME_DIR"
    fi
    exec bash "$HOME_DIR/install.sh" "$@"
fi
cd "$SELF_DIR"

SKIP_MODEL=0
START=1
for arg in "$@"; do
    case "$arg" in
        --skip-model) SKIP_MODEL=1 ;;
        --no-start) START=0 ;;
    esac
done

# --- 1. Platform ------------------------------------------------------------
ARCH="$(uname -m)"
# Speech-model dependencies (onnxruntime) have no Python 3.14 build for
# Intel Macs, and nothing is published for 3.15 yet.
if [ "$ARCH" = "arm64" ]; then MAX_MINOR=14; else MAX_MINOR=13; fi
MIN_MINOR=10

# --- 2. Find (or install) a compatible Python ---------------------------------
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

find_python() {
    PY=""
    FALLBACK=""
    local candidates=() minor dir candidate
    [ -n "$PYTHON" ] && candidates+=("$PYTHON")
    for minor in $(seq "$MAX_MINOR" -1 "$MIN_MINOR"); do
        for dir in /opt/homebrew/bin /usr/local/bin \
                   "/Library/Frameworks/Python.framework/Versions/3.$minor/bin"; do
            candidates+=("$dir/python3.$minor")
        done
        candidates+=("python3.$minor")
    done
    # Plain `python3` last, but never Apple's /usr/bin/python3: it is too
    # old, and on a Mac without developer tools merely running it pops up
    # an "install developer tools" dialog.
    [ "$(command -v python3)" != "/usr/bin/python3" ] && candidates+=("python3")

    for candidate in "${candidates[@]}"; do
        command -v "$candidate" >/dev/null 2>&1 || continue
        case "$(check_python "$candidate")" in
            ok) PY="$candidate"; return ;;
            noframework) [ -z "$FALLBACK" ] && FALLBACK="$candidate" ;;
        esac
    done
    return 0
}

find_python
BREW="$(command -v brew || ls /opt/homebrew/bin/brew /usr/local/bin/brew 2>/dev/null | head -n 1 || true)"
if [ -z "$PY" ] && [ -n "$BREW" ]; then
    say "🐍 Installing Python 3.13 with Homebrew (one time, a few minutes)"
    "$BREW" install python@3.13
    find_python
fi

if [ -z "$PY" ] && [ -n "$FALLBACK" ]; then
    PY="$FALLBACK"
    echo "⚠️  Using $PY. It isn't a Homebrew/python.org build, so the WisperAnk"
    echo "   app can't be built; it will run from the terminal instead."
fi
if [ -z "$PY" ]; then
    fail "WisperAnk needs Python 3.$MIN_MINOR–3.$MAX_MINOR (Apple's built-in Python 3.9 is too old).
   Easiest: install Homebrew from https://brew.sh, then run this installer again;
   it installs Python for you. Or install Python 3.13 from
   https://www.python.org/downloads/macos/ and run this installer again."
fi
say "✅ Using $("$PY" --version) at $(command -v "$PY")"

# --- 3. Virtual environment -------------------------------------------------
VENV_STATE="$( [ -x venv/bin/python ] && check_python venv/bin/python || echo missing )"
# Reuse the environment unless it's broken/too old, or a better (app-capable)
# Python is now available than the one it was made with.
if [ "$VENV_STATE" = ok ] || { [ "$VENV_STATE" = noframework ] && [ "$(check_python "$PY")" != ok ]; }; then
    say "♻️  Reusing the existing environment in venv/"
else
    say "📦 Creating a private Python environment in venv/"
    rm -rf venv
    "$PY" -m venv venv
fi

say "⬇️  Installing dependencies (a few minutes on first install)"
./venv/bin/python -m pip install --quiet --upgrade pip
./venv/bin/python -m pip install --quiet -r requirements.txt
./venv/bin/python -c "import faster_whisper, sounddevice, pynput, rumps, Quartz, AVFoundation" \
    || fail "Dependencies did not install correctly; see the errors above."

# --- 4. Speech model ----------------------------------------------------------
if [ "$SKIP_MODEL" = 0 ]; then
    say "🧠 Downloading the default speech model (base, ~150 MB, one time only)"
    CT2_VERBOSE=-1 ./venv/bin/python -c "
from faster_whisper import WhisperModel
WhisperModel('base', device='cpu', compute_type='int8')
print('   Model ready.')" \
        || echo "⚠️  Model download failed; WisperAnk retries when you first dictate."
fi

# --- 5. App -----------------------------------------------------------------------
if ! xcode-select -p >/dev/null 2>&1; then
    say "🧰 WisperAnk's app needs Apple's command line developer tools"
    echo "   A macOS window will ask to install them: click Install (a few minutes)."
    xcode-select --install >/dev/null 2>&1 || true
    for _ in $(seq 1 240); do  # wait up to 20 minutes
        xcode-select -p >/dev/null 2>&1 && break
        sleep 5
    done
fi
say "🔨 Building WisperAnk.app"
./build_app.sh || echo "⚠️  Skipped the app; it will run from the terminal instead."

say "🎉 WisperAnk is installed in $PWD"

if [ "$START" = 1 ]; then
    ./start_dictation.sh || true
fi

cat <<'NEXT'

Next steps:
  1. A "Set up WisperAnk" window walks you through three macOS permissions
     (Microphone, Input Monitoring, Accessibility). Allow all three.
  2. Click into any text field, hold Option+D (⌥D), speak, and release.

Later: open WisperAnk from Spotlight or Launchpad. Menu bar 🎙️ → Settings to
change the hotkey, model and more; 🎙️ → Start at Login to launch it
automatically. To update, run the installer again.
NEXT
