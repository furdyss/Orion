#!/bin/sh
set -e
cd "$(dirname "$0")"
if ! cmp -s requirements.txt .venv/ready; then
  python3 -m venv .venv
  .venv/bin/python -m pip install -q -r requirements.txt
  cp requirements.txt .venv/ready
fi
exec .venv/bin/python -m orion "$@"
