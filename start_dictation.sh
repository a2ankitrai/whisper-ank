#!/bin/bash
# Quick launcher: starts dictation in the background, immune to terminal
# close/hangup (SIGHUP) and closed shells. Logs go to dictation.log.
#
# Usage: ./start_dictation.sh [extra args passed to dictation.py]

cd "$(dirname "$0")"

if [ -f dictation.pid ] && kill -0 "$(cat dictation.pid)" 2>/dev/null; then
    echo "⚠️  Already running (PID $(cat dictation.pid)). Run ./stop_dictation.sh first."
    exit 1
fi
rm -f dictation.pid

if [ ! -x venv/bin/python ]; then
    echo "❌ Not installed yet. Run ./install.sh first."
    exit 1
fi

APP_BIN=WisperAnk.app/Contents/MacOS/WisperAnk
# (Re)build the app if it's missing, or if its copied Python no longer runs
# (e.g. `brew upgrade python` removed the version it was linked against).
if [ ! -x "$APP_BIN" ] || ! WisperAnk.app/Contents/MacOS/python-real -c "" 2>/dev/null; then
    echo "🔨 Building WisperAnk.app..."
    if ./build_app.sh; then
        echo "   (A rebuilt app may need its Accessibility / Input Monitoring"
        echo "    permissions re-granted — see README → Permissions.)"
    else
        echo "↪️  Falling back to running with the venv's Python directly."
        APP_BIN="./venv/bin/python"
        set -- -u dictation.py "$@"
    fi
fi

if [ "$APP_BIN" = "./venv/bin/python" ]; then
    nohup "$APP_BIN" "$@" >> dictation.log 2>&1 &
else
    # Run through the app bundle so the Dock shows "WisperAnk".
    nohup "$APP_BIN" "$@" > /dev/null 2>&1 &
fi
PID=$!
echo $PID > dictation.pid
disown

# Catch an immediate crash (bad flag, missing dependency...) instead of
# reporting success for a process that's already gone.
sleep 2
if ! kill -0 "$PID" 2>/dev/null; then
    rm -f dictation.pid
    echo "❌ WisperAnk exited right after starting. Last lines of dictation.log:"
    tail -n 15 dictation.log 2>/dev/null
    exit 1
fi

echo "✅ Started (PID $PID). Logs: tail -f dictation.log"
echo "   The first launch downloads the speech model, which can take a minute."
