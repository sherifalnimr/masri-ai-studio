#!/bin/bash
# Starts Masri AI Studio. The page opens in your browser; closing this window stops the app.
PROGRAM="$(cd "$(dirname "$0")" && pwd)"
cd "$PROGRAM/app" || exit 1
echo "Starting Masri AI Studio. Your browser will open in a few seconds."
echo "Keep this window open while you use the app. Close it to stop."
"$PROGRAM/env/bin/python" -X faulthandler app.py
status=$?
if [ $status -ne 0 ] && [ $status -ne 130 ]; then
  echo
  echo "The app stopped with an error. The details are above, and in the logs folder:"
  echo "$(dirname "$PROGRAM")/logs"
  read -r -p "Press Return to close."
fi
