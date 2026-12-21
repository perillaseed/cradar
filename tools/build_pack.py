#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""构建 cradar-pack（TASK-A05，DR-17/DR-23）。cradar-data-sync.yml 调用的就是本文件。
用法: python3 tools/build_pack.py --schema 1.6.9 --out dist/cradar-pack.json
"""
import argparse
import hashlib
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.data.stations import ORIGIN, STATIONS  # noqa: E402
from src.data.trains import TRAINS, ESTIMATED_STATIONS  # noqa: E402


def build_pack(schema_version):
    stations = []
    for s in STATIONS:
        d = dict(s)
        d['estimated'] = d.get('id') in ESTIMATED_STATIONS
        stations.append(d)
    trains = []
    for t in TRAINS:
        trains.append(dict(t))
    pack = {
        'schemaVersion': schema_version,
        'generatedAt': int(time.time()),
        'origin': ORIGIN,
        'stations': stations,
        'trains': trains,
        'estimatedStations': sorted(ESTIMATED_STATIONS),
        'source': 'plan-timetable',   # 计划时刻；真实余票/晚点需 BFF 上游
        'note': 'integrity sha256 见同名 .sha256；不兼容 schemaVersion 时前端放弃增量、全量重拉',
    }
    body = json.dumps(pack, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    pack['sha256'] = hashlib.sha256(body.encode('utf-8')).hexdigest()
    return pack


def main():
    ap = argparse.ArgumentParser()
    cfg_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'cradar_config.json')
    default_sv = '1.6.9'
    try:
        with open(cfg_path, encoding='utf-8') as f:
            default_sv = json.load(f).get('schemaVersion', default_sv)
    except OSError:
        pass
    ap.add_argument('--schema', default=default_sv)
    ap.add_argument('--out', default='dist/cradar-pack.json')
    a = ap.parse_args()

    pack = build_pack(a.schema)
    os.makedirs(os.path.dirname(a.out) or '.', exist_ok=True)
    with open(a.out, 'w', encoding='utf-8') as f:
        json.dump(pack, f, ensure_ascii=False, indent=1)
    with open(a.out + '.sha256', 'w', encoding='utf-8') as f:
        f.write(pack['sha256'] + '  ' + os.path.basename(a.out) + '\n')
    size = os.path.getsize(a.out)
    print('pack: %s  schema=%s  stations=%d trains=%d  %.1fKB  sha256=%s' % (
        a.out, pack['schemaVersion'], len(pack['stations']), len(pack['trains']),
        size / 1024.0, pack['sha256'][:12]))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
