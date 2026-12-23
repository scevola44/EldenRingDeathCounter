#!/bin/sh
# Build the Decky plugin ZIP: deck/out/erdc-deck.zip
set -eu
cd "$(dirname "$0")"
pnpm install --frozen-lockfile
pnpm run typecheck
pnpm run build
rm -rf out
plugin=out/erdc-deck
mkdir -p "$plugin/py_modules"
cp -r dist main.py overlay_window.py plugin.json package.json ../LICENSE ../THIRD_PARTY.md "$plugin/"
cp -r ../src/erdc "$plugin/py_modules/"
rm -rf "$plugin/py_modules/erdc/desktop"
find "$plugin" -name __pycache__ -prune -exec rm -rf {} +
(cd out && python3 -m zipfile -c erdc-deck.zip erdc-deck)
echo "Built deck/out/erdc-deck.zip"
