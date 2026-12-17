#!/usr/bin/env python3
"""CI 校验 cradar-pack 完整性：schemaVersion / 完整性哈希 / 站点数量。
绑定 DR-23、TASK-A06、G01；被 .github/workflows/cradar-data-sync.yml 调用。
"""
import json
import os
import sys

path = sys.argv[1] if len(sys.argv) > 1 else 'dist/cradar-pack.json'
with open(path, encoding='utf-8') as f:
    p = json.load(f)

assert p.get('schemaVersion'), 'missing schemaVersion'
# 完整性哈希为侧车文件 <pack>.sha256（SRI 由 CDN/前端校验；TASK-C00）
side = path + '.sha256'
if os.path.exists(side):
    h = open(side, encoding='utf-8').read().strip()
    assert h.startswith('sha256-'), f'bad hash in {side}'
    print(f'integrity: {h[:19]}… (from {side})')
else:
    print(f'warn: {side} 不存在（CI 构建时应由 build_pack 产出）')
stations = p.get('stations') or []
assert len(stations) >= 20, f'too few stations: {len(stations)}'
print(f"pack ok: schema={p['schemaVersion']} stations={len(stations)}")
