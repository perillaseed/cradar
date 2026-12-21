# -*- coding: utf-8 -*-
"""
cradarPack 构建器 (TASK-A05, 绑定 DR-17 / DR-23)
------------------------------------------------
产出 cradar-pack JSON：头部带 schemaVersion，供 SW 增量合并做版本兼容性判断。
pack 不进 git，由 cradar-data-sync workflow 上传 CDN；前端运行时下载。
"""
import json
import hashlib
import time
from typing import List

from .stations import ORIGIN, STATIONS
from .trains import TRAINS

SCHEMA_VERSION = "1.6.9"


def build_pack(origin: dict = ORIGIN, stations: List[dict] = None) -> dict:
    stations = stations if stations is not None else STATIONS
    pack = {
        "schemaVersion": SCHEMA_VERSION,
        "generatedAt": int(time.time()),
        "origin": origin,
        "stations": stations,
        "trains": [{"no": t["no"], "from": t["from"], "dep": t["dep"],
                    "stops": t["stops"]} for t in TRAINS],
        "dataSource": "12306/公开时刻表 标杆车次计划时刻（真实坐标+真实时长）；晚点由联网层叠加",
    }
    return pack


def pack_sha256(pack: dict) -> str:
    """SRI 完整性校验用哈希（TASK-C00）。"""
    raw = json.dumps(pack, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return "sha256-" + hashlib.sha256(raw).hexdigest()


def merge_incremental(local_pack: dict, delta: dict) -> dict:
    """SWR 增量合并 (DR-17)。

    若 delta.schemaVersion 与本地不兼容 -> 放弃合并、返回 None，
    由调用方触发全量拉取全新 pack，而不是继续 merge（避免字段丢失/错乱）。
    """
    if local_pack.get("schemaVersion") != delta.get("schemaVersion"):
        return None  # 版本不兼容，调用方应全量重拉
    merged = dict(local_pack)
    merged["stations"] = delta.get("stations", local_pack.get("stations"))
    merged["generatedAt"] = delta.get("generatedAt", local_pack.get("generatedAt"))
    return merged


if __name__ == "__main__":
    import sys
    p = build_pack()
    out = sys.argv[1] if len(sys.argv) > 1 else "cradar-pack.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump(p, f, ensure_ascii=False, indent=2)
    digest = pack_sha256(p)
    # 侧车哈希文件，供 CDN/前端做 SRI 完整性校验（TASK-C00）
    with open(out + ".sha256", "w", encoding="utf-8") as f:
        f.write(digest + "\n")
    print(f"wrote {out}  schemaVersion={SCHEMA_VERSION}  sha256={digest}")
