#!/bin/bash
set -euo pipefail
script_dir=$(cd -- "${BASH_SOURCE[0]%/*}" && pwd -P)
exec /usr/bin/python3 -B -E -s "$script_dir/deployment.py" preflight "$@"
