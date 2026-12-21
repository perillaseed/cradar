# -*- coding: utf-8 -*-
"""
CRadar LOD 与多边形抽稀  (TASK-C05, 绑定 DR-24 / 评审#15)
--------------------------------------------------------
Leaflet 默认 SVG 渲染上千 marker 会产生大量 DOM 节点，拖拽缩放卡顿。
策略：
* 低缩放级别(z<11) -> 只渲染聚合点城市 marker（不展开单站）；
* 中缩放(11<=z<13) -> 展开单站但启用 Canvas 渲染；
* 高缩放(z>=13)   -> 全量 marker + 等时面填充。
等时面 GeoJSON 顶点过多时用 Douglas-Peucker 抽稀，降低渲染压力。
"""

from __future__ import annotations

import math
from typing import List, Tuple

LOD_CLUSTER_MAX_ZOOM = 11     # <11 只显聚合
LOD_CANVAS_MIN_ZOOM = 11      # >=11 用 Canvas marker
LOD_FULL_MIN_ZOOM = 13        # >=13 全量

Point = Tuple[float, float]


def cradar_lod_level(zoom: float) -> str:
    """缩放级别 -> LOD 档位。"""
    if zoom < LOD_CLUSTER_MAX_ZOOM:
        return "CLUSTER"
    if zoom < LOD_FULL_MIN_ZOOM:
        return "CANVAS"
    return "FULL"


def cradar_visible_marker_count(total: int, zoom: float) -> int:
    """当前缩放下预计渲染的 marker 数（用于性能预算判断）。"""
    lv = cradar_lod_level(zoom)
    if lv == "CLUSTER":
        return max(1, int(total ** 0.6))   # 聚合后近似为城市数
    if lv == "CANVAS":
        return int(total * 0.6)
    return total


def _perp_dist(p: Point, a: Point, b: Point) -> float:
    """点到线段距离。"""
    (x, y), (x1, y1), (x2, y2) = p, a, b
    dx, dy = x2 - x1, y2 - y1
    if dx == 0 and dy == 0:
        return math.hypot(x - x1, y - y1)
    t = ((x - x1) * dx + (y - y1) * dy) / (dx * dx + dy * dy)
    t = max(0.0, min(1.0, t))
    return math.hypot(x - (x1 + t * dx), y - (y1 + t * dy))


def cradar_simplify_ring(ring: List[Point], tolerance: float = 0.01) -> List[Point]:
    """Douglas-Peucker 抽稀（Turf simplify 的等价实现，避免额外依赖）。

    tolerance 单位与坐标一致（经纬度度）。抽稀后顶点数保证 >=3（闭合环需 >=4），
    否则原样返回，避免产出非法 Polygon（评审#6）。
    """
    if len(ring) < 4:
        return list(ring)

    def _dp(pts, eps):
        if len(pts) < 3:
            return pts
        a, b = pts[0], pts[-1]
        idx, dmax = 0, 0.0
        for i in range(1, len(pts) - 1):
            d = _perp_dist(pts[i], a, b)
            if d > dmax:
                idx, dmax = i, d
        if dmax > eps:
            return _dp(pts[:idx + 1], eps) + _dp(pts[idx:], eps)[1:]
        return [a, b]

    out = _dp(list(ring), tolerance)
    if len(out) < 4:      # 退化兜底：不产出非法环
        return list(ring)
    return out
