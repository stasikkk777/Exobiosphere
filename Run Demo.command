#!/bin/bash

project_dir="$(cd "$(dirname "$0")" && pwd)" || exit 1
status=0
if command -v python3 >/dev/null 2>&1; then
    python3 "$project_dir/scheduler.py" --demo || status=$?
else
    printf '%s\n' "Python 3 is required to run the demo. The slides show the saved result."
    status=1
fi

if [[ -t 0 ]]; then
    printf '\nPress Enter to close the demo. '
    read -r _
fi
exit "$status"
