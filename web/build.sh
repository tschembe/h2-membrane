#!/bin/sh
# Collect the static site in dist/. Any web server can serve that folder.
set -e
cd "$(dirname "$0")/.."
rm -rf dist
mkdir dist
cp web/index.html web/style.css web/app.js web/plot.js web/view.js web/bridge.py \
   model.py units.py sweeps.py dist/
echo "Built dist/"
