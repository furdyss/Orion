#!/bin/sh
set -e
cd "$(dirname "$0")"
if ! cmp -s requirements.txt .venv/ready; then
  for py in python3.13 python3.12 python3.14 python3.11 python3.10 python3 none; do
    "$py" -c "import sys; sys.exit(not (3, 10) <= sys.version_info[:2] <= (3, 14))" 2>/dev/null && break
  done
  if [ "$py" = none ]; then
    echo "Potrzebny jest Python 3.13. Zainstaluj go ze strony python.org/downloads i spróbuj ponownie."
    exit 1
  fi
  echo "Instaluję biblioteki, to potrwa kilka minut..."
  "$py" -m venv --clear .venv
  .venv/bin/python -m pip install -q --disable-pip-version-check -r requirements.txt
  cp requirements.txt .venv/ready
fi
exec .venv/bin/python -m orion "$@"
