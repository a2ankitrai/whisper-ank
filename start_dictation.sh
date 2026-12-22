#!/bin/bash
# Starts WisperAnk in the background as a normal Mac app, so macOS asks for
# (and remembers) permissions for "WisperAnk" itself, whichever terminal you
# start it from. Logs go to dictation.log in this folder.
#
# Usage: ./start_dictation.sh [options for this run, see --help]

cd "$(dirname "$0")"
PID_FILE="$HOME/.whisper_dictation/wisperank.pid"
# Same location rule as build_app.sh.
if [ -n "$WISPERANK_APP_DIR" ]; then
    APP="$WISPERANK_APP_DIR/WisperAnk.app"
elif [ -d /Applications/WisperAnk.app ] && [ -w /Applications ]; then
    APP=/Applications/WisperAnk.app
else
    APP="$HOME/Applications/WisperAnk.app"
fi

# The PID in the file, if that process is still WisperAnk (PIDs get reused).
running_pid() {
    local pid
    pid="$(cat "$PID_FILE" 2>/dev/null)" || return 1
    [ -n "$pid" ] && ps -p "$pid" -o command= 2>/dev/null | grep -qE "dictation.py|MacOS/WisperAnk" && echo "$pid"
}

if pid="$(running_pid)"; then
    echo "⚠️  WisperAnk is already running (PID $pid). Stop it with ./stop_dictation.sh"
    exit 1
fi

if [ ! -x venv/bin/python ]; then
    echo "❌ Not installed yet. Run ./install.sh first."
    exit 1
fi

# Builds the app if it's missing or out of date (e.g. after `brew upgrade
# python`); an up-to-date app is left untouched.
if ./build_app.sh >/dev/null 2>build_error.txt; then
    rm -f build_error.txt
    open "$APP" --args "$@"
else
    echo "⚠️  Couldn't build the WisperAnk app ($(head -n 1 build_error.txt)); running"
    echo "   it from this terminal instead, so permissions go to your terminal app."
    rm -f build_error.txt
    nohup ./venv/bin/python -u dictation.py "$@" >> dictation.log 2>&1 &
    disown
fi

# Wait for it to come up, and report a crash instead of a false success.
for _ in $(seq 1 60); do
    sleep 0.5
    if pid="$(running_pid)"; then
        echo "✅ WisperAnk is running (PID $pid). Look for 🎙️ in the menu bar."
        echo "   First launch: allow the permissions it asks for. Logs: tail -f dictation.log"
        exit 0
    fi
done
echo "❌ WisperAnk didn't start. Last lines of dictation.log:"
tail -n 15 dictation.log 2>/dev/null
exit 1
