#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""构建离线瓦片清单（TASK-A04）。CI(cradar-data-sync.yml) 与 tools/build_pack.sh 都引用本脚本。
仅输出 z/x/y 清单 + URL 模板，不下载 png（png 由 cradar-data-sync 的抓图步骤/人工按清单抓取后传 CDN）。
用法: python3 tools/build_tile_manifest.py --out dist/cradar-tile-manifest.json
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.core.cradar_tiles import build_manifest  # noqa: E402
from src.data.stations import ORIGIN  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default='dist/cradar-tile-manifest.json')
    ap.add_argument('--center', default=None, help='lng,lat 默认取源站')
    ap.add_argument('--radius-km', type=float, default=2600.0)
    ap.add_argument('--min-z', type=int, default=5)
    ap.add_argument('--max-z', type=int, default=11)
    ap.add_argument('--tile-kb', type=float, default=18.0)
    ap.add_argument('--budget-mb', type=float, default=20.0)
    ap.add_argument('--url-template', default='tiles/{z}/{x}/{y}.png',
                    help='CDN 上瓦片地址模板；R2 可传 https://<host>/tiles/{z}/{x}/{y}.png')
    a = ap.parse_args()

    if a.center:
        lng, lat = [float(x) for x in a.center.split(',')]
        origin = dict(ORIGIN); origin['lng'] = lng; origin['lat'] = lat
    else:
        origin = ORIGIN
    m = build_manifest(origin, a.radius_km, a.min_z, a.max_z,
                       budget_bytes=int(a.budget_mb * 1024 * 1024),
                       url_template=a.url_template)
    m['center'] = {'lng': origin['lng'], 'lat': origin['lat']}
    m['radiusKm'] = a.radius_km

    os.makedirs(os.path.dirname(a.out) or '.', exist_ok=True)
    with open(a.out, 'w', encoding='utf-8') as f:
        json.dump(m, f, ensure_ascii=False, indent=1)
    # 同步前端可直接 <script> 引入的版本
    js_path = os.path.join(os.path.dirname(a.out), '..', 'web', 'js', 'cradar_tile_manifest.js')
    try:
        with open(js_path, 'w', encoding='utf-8') as f:
            f.write('window.CRadarTileManifest=' + json.dumps(m, ensure_ascii=False) + ';\n')
    except OSError:
        js_path = None
    print('tiles: %s  count=%s  sizeMB=%.2f  maxZ=%s' % (
        a.out, m.get('tileCount'), (m.get('estBytes', 0) or 0) / 1048576.0, m.get('zMax')))
    if js_path:
        print('frontend manifest:', js_path)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
