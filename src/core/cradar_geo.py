# -*- coding: utf-8 -*-
"""
CRadar 归桶规则 + 雷达圈半径投影
--------------------------------
绑定需求：DR-14（边界归桶规则）、DR-16（同心圆环半径映射 + 同方位防重叠）。

归桶规则（DR-14，写死左开右闭，伪代码注释同源）
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
等时圈按 1h 一层，共 6 档：<=1h / 2h / 3h / 4h / 6h / 8h（品牌色板绿→黄）。
边界归桶采用【左开右闭】(k-1*60, k*60]：
    * 60 分钟整  -> 归 1h 桶
    * 120 分钟整 -> 归 2h 桶
    * 121 分钟   -> 归 3h 桶   <-- 评审示例：2h01m 归 3h 桶
    * 超过软上限(默认 8h=480min) -> 归界外(None)，灰显不产面。
"""

from __future__ import annotations

import math

# 6 档桶上界（分钟），左开右闭。索引 0 -> <=60min
BUCKET_MAX_MIN = [60, 120, 180, 240, 360, 480]
BUCKET_LABEL = ["<=1h", "2h", "3h", "4h", "6h", "8h"]
# 品牌绿→黄 6 档色板
BUCKET_COLOR = ["#1B5E3A", "#3E8E4E", "#6FB04A", "#9CC63A", "#C7D22E", "#E8D321"]

# 雷达圈半径映射（DR-16）：1h -> 基准像素，线性映射
# 单一配置源：cradar_config.json（经 cradar_config.py 加载），与前端 cradar_config.js 保持一致
from src.core.cradar_config import ring_base_px as _ring_base_px, ring_px_per_hour as _ring_px_per_hour

RING_BASE_PX = _ring_base_px()      # 1h 对应像素半径（默认 60）
RING_PX_PER_HOUR = _ring_px_per_hour()   # 每小时增量像素（默认 60）
# 同方位防重叠：同一方位角上多站，按序 ±角度散开
AZIMUTH_SPREAD_DEG = 3.0


def cradar_bucket_of(duration_min: int, soft_cap_min: int = 480):
    """返回时长(分钟)所属桶索引 0..5；超软上限返回 None（界外）。

    >>> cradar_bucket_of(60)     # 整点归本桶
    0
    >>> cradar_bucket_of(121)    # 2h01m -> 3h 桶（index 2）
    2
    >>> cradar_bucket_of(600)    # 超 8h 界外
    """
    if duration_min < 0:
        return None
    for i, upper in enumerate(BUCKET_MAX_MIN):
        if duration_min <= upper:
            return i
    if duration_min <= soft_cap_min:
        return len(BUCKET_MAX_MIN) - 1
    return None


def cradar_ring_radius_px(duration_min: int) -> float:
    """时长 -> 雷达圈像素半径（线性映射，DR-16）。

    radius = RING_BASE_PX + (duration_min/60 - 1) * RING_PX_PER_HOUR
    1h -> 60px, 2h -> 120px, ... 8h -> 480px（与前端 cradar_config.js 一致，DR-16）。
    """
    hours = duration_min / 60.0
    return RING_BASE_PX + (hours - 1.0) * RING_PX_PER_HOUR


def cradar_km_to_deg_lat(km: float) -> float:
    """公里 -> 纬度度数（1° 纬 ≈ 111km）。"""
    return km / 111.0


def cradar_km_to_deg_lng(km: float, at_lat: float) -> float:
    """公里 -> 经度度数（按纬度 cos 校正，等距投影核心）。"""
    return km / (111.0 * max(1e-6, math.cos(math.radians(at_lat))))


def cradar_azimuth_spread(base_deg: float, order_index: int) -> float:
    """同方位多站防重叠：第 order_index 个站在基准方位上交替 ±散开。

    order 0 不偏移；1 -> +3°；2 -> -3°；3 -> +6° ... 避免 marker 完全重叠（DR-16）。
    """
    if order_index <= 0:
        return base_deg
    sign = 1 if order_index % 2 == 1 else -1
    step = (order_index + 1) // 2
    return base_deg + sign * step * AZIMUTH_SPREAD_DEG
