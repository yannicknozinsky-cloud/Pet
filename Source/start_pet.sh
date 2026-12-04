#!/bin/bash
# Startet das Desktop Pet (aus dem Ordner dieser Datei, mit venv falls vorhanden).
cd "$(dirname "$(readlink -f "$0")")" || exit 1
if [ -f ../venv/bin/activate ]; then source ../venv/bin/activate; fi
exec python3 main.py "$@"
