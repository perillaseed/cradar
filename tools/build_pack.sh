#!/bin/sh
# 本地构建 cradar-pack + 瓦片清单（与 CI cradar-data-sync.yml 同口径）
set -e
SV=$(python3 -c "import json;print(json.load(open('cradar_config.json')).get('schemaVersion','1.6.9'))")
mkdir -p dist
python3 tools/build_pack.py --out dist/cradar-pack.json --schema "$SV"
python3 -m src.core.cradar_tiles --out dist/cradar-tile-manifest.json || true
echo "built: dist/cradar-pack.json ($(du -h dist/cradar-pack.json|cut -f1)) schema=$SV"
