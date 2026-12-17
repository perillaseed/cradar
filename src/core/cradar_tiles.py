# -*- coding: utf-8 -*-
"""
离线瓦片清单与降级策略 (TASK-A04, 绑定 DR-02 / DR-23 / NFR-PERF-01)
--------------------------------------------------------------------
职责：
  1. Web Mercator 瓦片坐标换算（lng/lat <-> z/x/y）；
  2. 依据源站 + 最大等时半径，生成需要缓存的瓦片清单 manifest（z 从 minZoom..maxZoom）；
  3. 估算瓦片张数与体积，供构建期决定是否纳入离线包；
  4. 提供「瓦片缺失降级」判定：离线且本地无该瓦片时，前端退化为纯走廊面 + 散点，不报错。

设计约束（评审#14）：瓦片/二进制**不进 git**，manifest 描述清单，实际 .png 由
cradar-data-sync workflow 抓取后上传 CDN/对象存储；前端优先本地离线瓦片，
缺失回退在线 OSM，再失败降级纯面+散点。
"""
import math
from typing import Dict, List, Optional, Tuple

# 覆盖策略：全国高铁等时圈（源站北京南，最大 8h≈960km 半径）
# z5 全国概览 ~ z11 城市街区；>11 瓦片量爆炸，交给在线按需加载
DEFAULT_MIN_ZOOM = 5
DEFAULT_MAX_ZOOM = 11
# 单张 PNG 瓦片经验体积（用于估算，实际以 CDN 响应为准）
AVG_TILE_BYTES = 18 * 1024
# 离线包瓦片总预算：超过则只保留低缩放级别（低端设备/弱网友好，DR-21）
TILE_BUDGET_BYTES = 20 * 1024 * 1024  # gzip 前原始 PNG 预算约 20MB
EARTH_RADIUS_M = 6378137.0


def lng_to_tile_x(lng: float, z: int) -> float:
    return (lng + 180.0) / 360.0 * (2 ** z)


def lat_to_tile_y(lat: float, z: int) -> float:
    lat = max(min(lat, 85.05112878), -85.05112878)
    tan = math.tan(math.radians(lat))
    return (1.0 - math.asinh(tan) / math.pi) / 2.0 * (2 ** z)


def tile_x_to_lng(x: int, z: int) -> float:
    return x / (2 ** z) * 360.0 - 180.0


def tile_y_to_lat(y: int, z: int) -> float:
    n = math.pi - 2.0 * math.pi * y / (2 ** z)
    return math.degrees(math.atan(math.sinh(n)))


def deg_lat_per_km() -> float:
    return 1.0 / 111.0


def bbox_from_radius(origin: Dict, radius_km: float) -> Tuple[float, float, float, float]:
    """由源站与半径（km）估算经纬度包围盒 (minLng, minLat, maxLng, maxLat)。
    经度按纬度 cos 校正，避免高纬过宽。"""
    lat = origin["lat"]
    lng = origin["lng"]
    dLat = radius_km / 111.0
    dLng = radius_km / (111.0 * max(math.cos(math.radians(lat)), 0.01))
    return (lng - dLng, lat - dLat, lng + dLng, lat + dLat)


def tile_range(bbox: Tuple[float, float, float, float], z: int) -> Tuple[int, int, int, int]:
    """返回 (xMin, xMax, yMin, yMax)，已裁剪到 [0, 2^z-1]。"""
    minLng, minLat, maxLng, maxLat = bbox
    n = 2 ** z
    x0 = int(math.floor(lng_to_tile_x(minLng, z)))
    x1 = int(math.floor(lng_to_tile_x(maxLng, z)))
    y0 = int(math.floor(lat_to_tile_y(maxLat, z)))  # 北纬 y 小
    y1 = int(math.floor(lat_to_tile_y(minLat, z)))
    x0 = max(0, min(x0, n - 1))
    x1 = max(0, min(x1, n - 1))
    y0 = max(0, min(y0, n - 1))
    y1 = max(0, min(y1, n - 1))
    return (x0, x1, y0, y1)


def count_tiles(bbox, zMin, zMax) -> Dict[int, int]:
    out = {}
    for z in range(zMin, zMax + 1):
        x0, x1, y0, y1 = tile_range(bbox, z)
        out[z] = max(0, (x1 - x0 + 1)) * max(0, (y1 - y0 + 1))
    return out


def build_manifest(origin: Dict, radius_km: float = 960.0,
                   z_min: int = DEFAULT_MIN_ZOOM, z_max: int = DEFAULT_MAX_ZOOM,
                   budget_bytes: int = TILE_BUDGET_BYTES,
                   url_template: str = "tiles/{z}/{x}/{y}.png") -> Dict:
    """生成离线瓦片清单。超预算时从高缩放级别逐级裁剪，保证低级别（概览）先入包。"""
    bbox = bbox_from_radius(origin, radius_km)
    per_z = count_tiles(bbox, z_min, z_max)
    # 从高 z 往低 z 裁剪，直到体积预算内
    kept = dict(per_z)
    effective_max = z_max
    while z_max >= z_min and sum(kept.values()) * AVG_TILE_BYTES > budget_bytes:
        kept.pop(z_max, None)
        z_max -= 1
        effective_max = z_max
    total = sum(kept.values())
    return {
        "bbox": {"minLng": bbox[0], "minLat": bbox[1], "maxLng": bbox[2], "maxLat": bbox[3]},
        "zMin": z_min,
        "zMax": effective_max,
        "requestedZMax": z_max if effective_max == z_max else effective_max,
        "urlTemplate": url_template,
        "perZoom": kept,
        "tileCount": total,
        "estBytes": total * AVG_TILE_BYTES,
        "avgTileBytes": AVG_TILE_BYTES,
        "budgetBytes": budget_bytes,
        "overBudget": total * AVG_TILE_BYTES > budget_bytes,
        "attribution": "&copy; OpenStreetMap contributors",
    }


def tile_url(manifest: Dict, z: int, x: int, y: int) -> str:
    tpl = manifest.get("urlTemplate", "tiles/{z}/{x}/{y}.png")
    return tpl.replace("{z}", str(z)).replace("{x}", str(x)).replace("{y}", str(y))


def classify_tile_availability(manifest: Optional[Dict], offline: bool,
                               local_has_tile: bool, online_ok: bool) -> str:
    """瓦片可得性决策（前端降级用）。
    返回：
      'OFFLINE_LOCAL'  离线且本地有瓦片 -> 用本地
      'ONLINE'         在线 -> 用在线 OSM
      'DEGRADED_FLAT'  离线或无网且本地缺失 -> 纯走廊面+散点（不报错）
    """
    if offline:
        return "OFFLINE_LOCAL" if local_has_tile else "DEGRADED_FLAT"
    if online_ok:
        return "ONLINE"
    # 声称在线但取不到：仍降级
    return "DEGRADED_FLAT"


if __name__ == "__main__":
    import json
    import sys
    from ..data.stations import ORIGIN
    m = build_manifest(ORIGIN)
    out = sys.argv[1] if len(sys.argv) > 1 else "cradar-tile-manifest.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump(m, f, ensure_ascii=False, indent=2)
    print(f"wrote {out}  tiles={m['tileCount']}  estMB={m['estBytes']/1048576:.1f}  z={m['zMin']}..{m['zMax']}")
