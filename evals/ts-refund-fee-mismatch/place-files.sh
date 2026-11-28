#!/usr/bin/env bash
set -eu
python3 "$(dirname "$0")/../build_case.py" "$(dirname "$0")" .
