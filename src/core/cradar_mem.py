# -*- coding: utf-8 -*-
"""
CRadar 内存预算与过载降级  (TASK-C06, 绑定 DR-21 / 评审#12)
----------------------------------------------------------
cradar-pack gzip <= 20MB 是【压缩后】大小，解压后内存占用更大（约 3~6 倍），
低端设备（移动端 / 微信内置浏览器 WebView）可能 JS 内存溢出。

策略
----
* 以「可达站点数 × 单站内存估算」预估渲染与缓存占用；
* 超过 soft 阈值 -> 主动收缩（降 LOD / 丢弃远端桶 / 清旧 pack 缓存）；
* 超过 hard 阈值 -> 不渲染等时面，直接返回 MEMORY_LOW 空态：
  “设备内存不足，请尝试清理缓存”。
"""

from __future__ import annotations

from dataclasses import dataclass

# 单站近似常驻内存（字节）：聚合项 + 时刻 + DOM/Canvas 缓存
BYTES_PER_STATION = 4096
# 等时面多边形顶点近似占用
BYTES_PER_POLYGON_VERTEX = 128

# 阈值（移动端实测经验值，低端 WebView 可用 JS 堆常 < 256MB）
SOFT_LIMIT_BYTES = 64 * 1024 * 1024    # 64MB：开始主动收缩
HARD_LIMIT_BYTES = 160 * 1024 * 1024   # 160MB：直接降级空态


@dataclass
class MemDecision:
    level: str            # OK | SOFT | HARD
    estimated_bytes: int
    message: str = ""
    shrink: bool = False  # 是否需要主动收缩（降 LOD / 清缓存）


def cradar_estimate_bytes(station_count: int, polygon_vertex_count: int = 0) -> int:
    """估算当前数据集常驻内存占用（字节）。"""
    return station_count * BYTES_PER_STATION + polygon_vertex_count * BYTES_PER_POLYGON_VERTEX


def cradar_check_memory(station_count: int, polygon_vertex_count: int = 0,
                        soft: int = SOFT_LIMIT_BYTES, hard: int = HARD_LIMIT_BYTES) -> MemDecision:
    """内存过载判定。HARD 时上层必须渲染“设备内存不足”空态，不得继续渲染等时面。"""
    est = cradar_estimate_bytes(station_count, polygon_vertex_count)
    if est >= hard:
        return MemDecision("HARD", est,
                           "设备内存不足，请尝试清理缓存", shrink=True)
    if est >= soft:
        return MemDecision("SOFT", est,
                           "数据量较大，已自动降低渲染精度", shrink=True)
    return MemDecision("OK", est, "")
