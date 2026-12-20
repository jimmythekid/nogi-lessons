#!/bin/sh
# Rebuild the site from Logseq and push it to GitHub Pages.
set -e
cd "$(dirname "$0")"
python3 build.py
git add -A
if git diff --cached --quiet; then
  echo "No changes to publish."
  exit 0
fi
git commit -m "Update lessons $(date +%Y-%m-%d)"
git push
