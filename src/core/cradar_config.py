# -*- coding: utf-8 -*-
"""
CRadar 配置加载器（单一配置源）
------------------------------
读取仓库根目录 cradar_config.json，供 Python 算法/离线图使用。
前端 web/js/cradar_config.js 须与之保持一致；tests/test_config_parity.js 自动校验两端。
绑定需求：DR-16（半径映射）、DR-21（内存阈值）、DR-24（LOD）、DR-14（归桶）。
"""
from __future__ import annotations

import json
import os
from functools import lru_cache

_CONFIG_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "cradar_config.json")


@lru_cache(maxsize=1)
def cradar_config() -> dict:
    """加载 cradar_config.json（缓存）。缺失时回退到内置默认值，保证不崩。"""
    try:
        with open(_CONFIG_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return _fallback()


def _fallback() -> dict:
    return {
        "ring": {"basePx": 60.0, "pxPerHour": 60.0, "maxHours": 8},
        "bucket": {"stepMin": 60, "maxMin": 480},
        "memory": {"softMb": 64, "hardMb": 160},
        "lod": {"clusterBelowZoom": 11, "canvasBelowZoom": 13, "turfTolerance": 0.01},
        "delay": {"realtimeWindowHours": 3},
    }


def ring_base_px() -> float:
    return float(cradar_config()["ring"]["basePx"])


def ring_px_per_hour() -> float:
    return float(cradar_config()["ring"]["pxPerHour"])


def memory_soft_mb() -> int:
    return int(cradar_config()["memory"]["softMb"])


def memory_hard_mb() -> int:
    return int(cradar_config()["memory"]["hardMb"])


def lod_cluster_below_zoom() -> int:
    return int(cradar_config()["lod"]["clusterBelowZoom"])


def lod_canvas_below_zoom() -> int:
    return int(cradar_config()["lod"]["canvasBelowZoom"])


def delay_window_hours() -> int:
    return int(cradar_config()["delay"]["realtimeWindowHours"])
