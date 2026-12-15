#!/usr/bin/env bash
set -euo pipefail
SRC="${1:?usage: sync.sh <path to evince-email-triage/claude-skills>}"
DST="$(cd "$(dirname "$0")" && pwd)/skills"
for s in board-layout brief-ui ignore-actions meeting-prep outlook-action-board triage-board; do
  rm -rf "$DST/$s"
  mkdir -p "$DST/$s"
  (cd "$SRC/$s" && tar cf - --exclude=tests --exclude=__pycache__ --exclude=spike --exclude='*.pyc' .) | (cd "$DST/$s" && tar xf -)
done
echo "synced $DST"
