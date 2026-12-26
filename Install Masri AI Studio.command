#!/bin/bash
here="$(cd "$(dirname "$0")" && pwd)"
[ -f "$here/install.sh" ] || here="$here/App files"  # the layout inside the DMG
/bin/bash "$here/install.sh"
status=$?
echo
read -r -p "Press Return to close."
exit $status
