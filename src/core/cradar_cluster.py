# -*- coding: utf-8 -*-
"""
CRadar 城市聚合 + 等时面凸包退化防御
------------------------------------
绑定需求：DR-31（同城多站聚合规则）、评审#6（桶内站点数 <3 不产非法 Polygon）。

聚合规则（DR-31，v1.6.7 起确立）
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
* 同一城市多个高铁站 -> 只显示【城市名 + 最短站时长】，保留子站列表供星状展开；
* 同一城市仅一个高铁站 -> 显示【站名 + 时长】；
* 同城互达只走高铁直达、节点=高铁站，不引入接驳时长（DR-25，本模块不做互达计算，仅聚合呈现）。

凸包退化防御（评审#6）
~~~~~~~~~~~~~~~~~~~~~~
桶内站点数 n：
    n == 0 -> 不产面（空）
    n == 1 -> 退化为单点，输出散点 marker，不产 Polygon
    n == 2 -> 退化为线段，输出散点 marker，不产 Polygon
    n >= 3 -> 正常求凸包并平滑，产合法 Polygon
任何情况下都不得输出顶点 <3 的非法 polygon，否则 GeoJSON 渲染报错。
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional


def cradar_cluster_stations(stations: List[dict]) -> List[dict]:
    """按 cityId 聚合站点列表。

    入站项形如：
        {"stationId":..., "cityId":..., "city":..., "station":...,
         "lng":..., "lat":..., "duration_min":...}
    返回聚合项：
        多站 -> {"kind":"city", "cityId", "city", "duration_min"(最短),
                 "children":[子站...], "count":n}
        单站 -> {"kind":"station", "stationId", "city", "station",
                 "duration_min", "lng", "lat", "count":1}
    """
    by_city: Dict[str, List[dict]] = {}
    for s in stations:
        by_city.setdefault(s["cityId"], []).append(s)

    out: List[dict] = []
    for city_id, group in by_city.items():
        if len(group) == 1:
            s = group[0]
            out.append({
                "kind": "station",
                "stationId": s["stationId"],
                "cityId": city_id,
                "city": s["city"],
                "station": s["station"],
                "duration_min": s["duration_min"],
                "lng": s["lng"],
                "lat": s["lat"],
                "count": 1,
            })
        else:
            shortest = min(group, key=lambda x: x["duration_min"])
            out.append({
                "kind": "city",
                "cityId": city_id,
                "city": shortest["city"],
                "duration_min": shortest["duration_min"],  # 代表值取最短站时长
                "lng": shortest["lng"],
                "lat": shortest["lat"],
                "children": sorted(group, key=lambda x: x["duration_min"]),
                "count": len(group),
            })
    return out


def cradar_convex_hull(points: List[tuple]) -> List[tuple]:
    """Andrew 单调链求凸包。points 为 [(x,y),...]。顶点数不足时原样返回（由调用方判断）。"""
    pts = sorted(set(points))
    if len(pts) <= 1:
        return pts

    def _cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower: List[tuple] = []
    for p in pts:
        while len(lower) >= 2 and _cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    upper: List[tuple] = []
    for p in reversed(pts):
        while len(upper) >= 2 and _cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def cradar_build_isochrone_polygon(points: List[tuple]):
    """桶内站点 -> 等时面 GeoJSON polygon 坐标，含退化防御（评审#6）。

    返回：
        {"type":"Polygon","coordinates":[[...]]}  当 n>=3
        {"type":"Scatter","points":[...]}          当 n<3（退化，不产非法面）
        None                                       当 n==0
    保证不输出顶点 <3 的 Polygon。
    """
    n = len(points)
    if n == 0:
        return None
    if n < 3:
        return {"type": "Scatter", "points": [list(p) for p in points]}
    hull = cradar_convex_hull(points)
    if len(hull) < 3:  # 共线退化兜底
        return {"type": "Scatter", "points": [list(p) for p in points]}
    ring = hull + [hull[0]]  # GeoJSON 线性环闭合
    return {"type": "Polygon", "coordinates": [[list(p) for p in ring]]}
