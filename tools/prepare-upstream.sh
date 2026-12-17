#!/bin/sh
# Keep shell setup small; source management and validation live in Python.
set -eu
case "$0" in
    */*) script_dir="${0%/*}" ;;
    *) script_dir='.' ;;
esac
script_dir="$(CDPATH= cd -- "$script_dir" && pwd)"

if [ -n "${PYTHON:-}" ]; then
    exec "$PYTHON" -B "$script_dir/prepare-upstream.py" "$@"
fi
for python_cmd in python3 python py; do
    if command -v "$python_cmd" >/dev/null 2>&1 &&
       "$python_cmd" -c 'import sys; sys.exit(sys.version_info < (3, 9))' >/dev/null 2>&1; then
        exec "$python_cmd" -B "$script_dir/prepare-upstream.py" "$@"
    fi
done
printf '%s\n' 'Python 3.9 or newer is required; set PYTHON to its executable.' >&2
exit 1
