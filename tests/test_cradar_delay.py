# -*- coding: utf-8 -*-
"""晚点叠加单元测试 (DR-27)：3h 窗口边界 / 前站推算 / 接口失败降级 / 引擎不阻塞。"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.core.cradar_delay import (
    resolve_delay, classify_window, apply_delay_to_departure,
    SRC_LIVE, SRC_PRECURSOR, SRC_SCHEDULE, DELAY_WINDOW_MIN,
)
from src.core.engine import CRadarIsochroneEngine, EngineOptions


def test_classify_window_boundaries():
    now = 600  # 10:00
    assert classify_window(590, now) == "PAST"                 # 已发
    assert classify_window(600, now) == "LIVE"                 # 恰好现在=未发车,窗口内
    assert classify_window(600 + 180, now) == "LIVE"           # 3h 整仍在实时窗
    assert classify_window(600 + 181, now) == "FUTURE"         # 超 3h
    assert classify_window(601, now) == "LIVE"


def test_live_delay_within_window():
    now = 600
    d = resolve_delay(660, now, live_delay=15)   # 11:00 发, 晚点15
    assert d.delay_min == 15 and d.source == SRC_LIVE
    assert d.approximated is False and d.degraded is False


def test_live_delay_none_degrades_to_schedule():
    now = 600
    d = resolve_delay(660, now, live_delay=None)  # 接口取不到
    assert d.delay_min == 0 and d.source == SRC_SCHEDULE and d.degraded is True


def test_future_uses_precursor_approximation():
    now = 600
    d = resolve_delay(600 + 300, now, precursor_delay=22)  # 5h后, 前站推算22
    assert d.delay_min == 22 and d.source == SRC_PRECURSOR and d.approximated is True


def test_future_no_precursor_degrades():
    now = 600
    d = resolve_delay(600 + 300, now, precursor_delay=None)
    assert d.delay_min == 0 and d.source == SRC_SCHEDULE and d.degraded is True


def test_past_returns_schedule():
    d = resolve_delay(500, 600, live_delay=99)
    assert d.delay_min == 0 and d.source == SRC_SCHEDULE


def test_apply_delay_to_departure():
    dep, d = apply_delay_to_departure(660, 600, live_delay=12)
    assert dep == 672 and d.source == SRC_LIVE


def test_engine_delay_not_blocking_and_bumps_total():
    """引擎：接口失败降级时仍出结果(total 不变)；有晚点则 total 增加。"""
    eng = CRadarIsochroneEngine()
    base = eng.compute(EngineOptions(mode="FASTEST_ARRIVAL", now_hh=8, now_mm=0))
    # 降级（live_delay=None）不应抛错，结果与计划一致
    deg = eng.compute(EngineOptions(now_hh=8, now_mm=0, live_delay=None))
    assert len(deg) == len(base)
    assert all(r.delay_min == 0 for r in deg)
    # 注入实时晚点 30min：可达站 total 应 >= 计划（晚点推迟到达）
    live = eng.compute(EngineOptions(now_hh=8, now_mm=0, live_delay=30))
    base_by_id = {r.stationId: r.total_min for r in base}
    for r in live:
        assert r.total_min >= base_by_id[r.stationId]
        assert r.delay_source in (SRC_LIVE, SRC_SCHEDULE, SRC_PRECURSOR)


def test_engine_delay_source_live_within_3h():
    """8:00 查，下一班在 3h 内 -> 注入 live_delay 后源站标 LIVE 且 delayed。"""
    eng = CRadarIsochroneEngine()
    res = eng.compute(EngineOptions(now_hh=8, now_mm=0, live_delay=20))
    # 至少有一个站拿到 LIVE 晚点（下一班在窗口内）
    assert any(r.delay_source == SRC_LIVE and r.delayed for r in res)


if __name__ == "__main__":
    import pytest
    sys.exit(pytest.main([__file__, "-v"]))
