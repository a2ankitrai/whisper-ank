#!/bin/bash
# Stops WisperAnk (however it was started).

cd "$(dirname "$0")"
PID_FILE="$HOME/.whisper_dictation/wisperank.pid"
# dictation.pid: written by older versions of start_dictation.sh.
PID="$(cat "$PID_FILE" 2>/dev/null || cat dictation.pid 2>/dev/null)"

# Only signal it if it's still WisperAnk: a stale file may name a reused PID.
if [ -z "$PID" ] || ! ps -p "$PID" -o command= 2>/dev/null | grep -qE "dictation.py|MacOS/WisperAnk"; then
    echo "WisperAnk isn't running."
    rm -f "$PID_FILE" dictation.pid
    exit 0
fi

kill "$PID"
# Escalate if the process is wedged in a blocking system call.
for _ in 1 2 3 4 5; do
    kill -0 "$PID" 2>/dev/null || break
    sleep 1
done
if kill -0 "$PID" 2>/dev/null; then
    echo "⚠️  PID $PID did not exit, sending SIGKILL."
    kill -9 "$PID" 2>/dev/null
fi
rm -f "$PID_FILE" dictation.pid
echo "✅ Stopped WisperAnk."
