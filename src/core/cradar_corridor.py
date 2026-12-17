# -*- coding: utf-8 -*-
"""
CRadar 走廊等时面（Corridor Isochrone）  (TASK-C02, 绑定 DR-02/评审#15)
----------------------------------------------------------------------
有瓦片时的默认视图：不再用“同心圆 + 凸包”硬套，而是沿【高铁走廊】把
源站→各方向站点的连线缓冲成带状多边形（走廊拉伸面），更贴合真实铁路走向。

与雷达圈的关系（DR-09 视图降级）
* 有瓦片 -> 本模块产走廊等时面（Leaflet GeoJSON 多边形）；
* 无瓦片 -> 退化为 cradar_cluster / radarring 的同心圆环视图；
* 两者共用同一份 engine.compute() 输出（桶、时长、晚点一致），仅渲染层不同。

走廊构建算法
~~~~~~~~~~~~
1. 按桶取站点；桶内 n<3 -> 退化为散点（复用凸包模块的退化防御，评审#6）。
2. 站点按【方位角】聚类成若干走廊（相邻方位差 <= CORRIDOR_ANGLE_DEG 归同一走廊）。
3. 每条走廊：源站 -> 按距源站由近及远的站点串成折线（近似铁路走向）；
   折线沿法线左右各偏移 halfWidthKm 生成带状多边形（buffer）。
4. 同桶多走廊 -> GeoJSON MultiPolygon；单走廊 -> Polygon。
5. 顶点过多时 Douglas-Peucker 抽稀（复用 cradar_lod，评审#15）。

如实说明：走廊折线是“源站→站点”的直线近似，非真实铁路几何线形；
上线后可用真实线路矢量替换折线，接口不变。
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Tuple

from .cradar_geo import cradar_bucket_of, BUCKET_COLOR, BUCKET_LABEL
from .cradar_lod import cradar_simplify_ring as cradar_simplify

# 走廊方位聚类阈值：相邻站方位差 <= 该值(度)归同一走廊
CORRIDOR_ANGLE_DEG = 22.0
# 走廊半宽（公里）：带状多边形单侧宽度，随桶略微增大
CORRIDOR_HALF_WIDTH_KM = 14.0
# 抽稀容差（度）
_SIMPLIFY_TOL = 0.008

Point = Tuple[float, float]


def _azimuth(o: Point, p: Point) -> float:
    """源站 o 到 p 的方位角（度，0=正北，顺时针）。"""
    lat1, lat2 = math.radians(o[1]), math.radians(p[1])
    dlon = math.radians(p[0] - o[0])
    x = math.sin(dlon) * math.cos(lat2)
    y = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(dlon)
    return (math.degrees(math.atan2(x, y)) + 360.0) % 360.0


def _ang_diff(a: float, b: float) -> float:
    d = abs(a - b) % 360.0
    return d if d <= 180.0 else 360.0 - d


def _km_to_deg_lat(km: float) -> float:
    return km / 111.0


def _km_to_deg_lng(km: float, at_lat: float) -> float:
    return km / (111.0 * max(1e-6, math.cos(math.radians(at_lat))))


def _dest(o: Point, az_deg: float, km: float) -> Point:
    """从 o 沿方位角 az 前进 km，返回经纬度（等距近似）。"""
    lat1 = math.radians(o[1])
    lon1 = math.radians(o[0])
    br = math.radians(az_deg)
    dr = km / 6371.0
    lat2 = math.asin(math.sin(lat1) * math.cos(dr) + math.cos(lat1) * math.sin(dr) * math.cos(br))
    lon2 = lon1 + math.atan2(math.sin(br) * math.sin(dr) * math.cos(lat1),
                             math.cos(dr) - math.sin(lat1) * math.sin(lat2))
    return (math.degrees(lon2), math.degrees(lat2))


def _buffer_polyline(origin: Point, pts: List[Point], half_width_km: float) -> List[Point]:
    """把 源站+走廊站点 折线缓冲成闭合带状多边形（左右法线偏移）。

    返回闭合环坐标 [p0,p1,...,pn, pn',...,p0']（不重复首点，调用方闭合）。
    pts 已按距源站由近及远排序；折线起点为 origin。
    """
    line = [origin] + list(pts)
    if len(line) == 1:
        # 单点：退化为小圆（近似）
        ring = []
        for a in range(0, 360, 30):
            ring.append(_dest(origin, a, half_width_km))
        return ring

    left: List[Point] = []
    right: List[Point] = []
    for i in range(len(line)):
        # 切线方向
        if i == 0:
            dx = line[1][0] - line[0][0]
            dy = line[1][1] - line[0][1]
        elif i == len(line) - 1:
            dx = line[i][0] - line[i - 1][0]
            dy = line[i][1] - line[i - 1][1]
        else:
            dx = line[i + 1][0] - line[i - 1][0]
            dy = line[i + 1][1] - line[i - 1][1]
        # 法线（单位），lat 方向按 km 换算修正
        nx, ny = -dy, dx
        nlen = math.hypot(nx, ny)
        if nlen < 1e-9:
            nx, ny = 0.0, 1.0
            nlen = 1.0
        nx /= nlen
        ny /= nlen
        lat = line[i][1]
        off_lng = _km_to_deg_lng(half_width_km, lat)
        off_lat = _km_to_deg_lat(half_width_km)
        left.append((line[i][0] + nx * off_lng, line[i][1] + ny * off_lat))
        right.append((line[i][0] - nx * off_lng, line[i][1] - ny * off_lat))

    ring = left + list(reversed(right))
    ring = cradar_simplify(ring, _SIMPLIFY_TOL)
    return ring


def cradar_build_corridors(origin: Point,
                           points: List[Point],
                           half_width_km: float = CORRIDOR_HALF_WIDTH_KM):
    """桶内站点 -> 走廊等时面 GeoJSON geometry，含退化防御（评审#6）。

    返回：
        {"type":"Polygon","coordinates":[ring]}        单走廊
        {"type":"MultiPolygon","coordinates":[...]}     多走廊
        {"type":"Scatter","points":[...]}               n<3 退化
        None                                            n==0
    """
    n = len(points)
    if n == 0:
        return None
    if n < 3:
        return {"type": "Scatter", "points": [list(p) for p in points]}

    # 按方位角聚类成走廊
    annotated = [(p, _azimuth(origin, p)) for p in points]
    annotated.sort(key=lambda x: x[1])
    corridors: List[List[Tuple[Point, float]]] = []
    for p, az in annotated:
        placed = False
        for cor in corridors:
            mean_az = sum(a for _, a in cor) / len(cor)
            if _ang_diff(az, mean_az) <= CORRIDOR_ANGLE_DEG:
                cor.append((p, az))
                placed = True
                break
        if not placed:
            corridors.append([(p, az)])

    polys: List[List[List[float]]] = []
    for cor in corridors:
        # 走廊内站点按距源站由近及远排序
        cor_sorted = sorted(cor, key=lambda t: math.hypot(t[0][0] - origin[0], t[0][1] - origin[1]))
        pts = [t[0] for t in cor_sorted]
        if len(pts) == 1:
            # 单站走廊：产一个小圆 polygon（仍合法），不进散点（整体已 n>=3）
            ring = _buffer_polyline(origin, pts, half_width_km)
        else:
            ring = _buffer_polyline(origin, pts, half_width_km)
        if len(ring) < 4:  # 退化兜底：闭合后至少 4 点
            continue
        closed = ring + [ring[0]]
        polys.append([[list(p) for p in closed]])

    if not polys:
        return {"type": "Scatter", "points": [list(p) for p in points]}
    if len(polys) == 1:
        return {"type": "Polygon", "coordinates": polys[0]}
    return {"type": "MultiPolygon", "coordinates": polys}


def cradar_build_corridor_feature_collection(origin: Point,
                                             buckets_geo: Dict[int, dict]) -> dict:
    """把 {桶索引: geometry} 打包成 GeoJSON FeatureCollection（供 Leaflet 直接加载）。

    每个 feature 带 bucket/label/color，前端按 color 上色；Scatter 类型带 kind=scatter
    供前端渲染散点 marker 而非多边形。
    """
    features = []
    for b in sorted(buckets_geo.keys()):
        geo = buckets_geo[b]
        if geo is None:
            continue
        if geo.get("type") == "Scatter":
            features.append({
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": geo["points"][0]} if geo["points"] else None,
                "properties": {"bucket": b, "label": BUCKET_LABEL[b] if b < len(BUCKET_LABEL) else str(b),
                               "color": BUCKET_COLOR[b] if b < len(BUCKET_COLOR) else "#999",
                               "kind": "scatter", "points": geo["points"]},
            })
        else:
            features.append({
                "type": "Feature",
                "geometry": geo,
                "properties": {"bucket": b,
                               "label": BUCKET_LABEL[b] if b < len(BUCKET_LABEL) else str(b),
                               "color": BUCKET_COLOR[b] if b < len(BUCKET_COLOR) else "#999",
                               "kind": "corridor"},
            })
    return {"type": "FeatureCollection", "features": features}


def cradar_corridor_buckets(engine_results, origin: Point,
                            bucket_filter: Optional[List[int]] = None) -> Dict[int, dict]:
    """engine.compute() 结果 -> {桶: 走廊GeoJSON}。复用桶分组与退化防御。"""
    grouped: Dict[int, List[Point]] = {}
    for r in engine_results:
        if r.bucket is None:
            continue
        if bucket_filter and not (bucket_filter[0] <= r.bucket <= bucket_filter[1]):
            continue
        grouped.setdefault(r.bucket, []).append((r.lng, r.lat))
    out: Dict[int, dict] = {}
    for b, pts in grouped.items():
        out[b] = cradar_build_corridors(origin, pts)
    return out
