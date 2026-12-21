# -*- coding: utf-8 -*-
"""
CRadar 底层时间工具集  (TASK-B00, 绑定 FR-ISO-02 / FR-ISO-04)

约定
----
* 所有“时刻”统一折算为【自当日 00:00 起的分钟数】int，记为 ``abs_min``。
* 跨天车次用 ``day_offset`` 表示：0=当天到达, 1=次日, 2=第三日 ...
  折算公式： ``abs_min = hh * 60 + mm + day_offset * 1440``
* “当前出发时刻”为 ``now_abs_min``（用户当前时刻折算的分钟数，可 >1440 表示跨到次日操作）。
* 边界：0 点整 (00:00) 视为 day_offset 进位后的 1440 而非 0；已发车判定为严格小于当前时刻。

本模块是整个等时圈算法的基础——一旦此处出错，上层 compute() 全部错误，
因此必须有独立单元测试（tests/test_cradar_time.py），覆盖跨天 / 0 点边界 / 已发车过滤。
"""

from __future__ import annotations

MIN_PER_DAY = 1440


def cradar_to_absolute_min(hh: int, mm: int, day_offset: int = 0) -> int:
    """把 (时, 分, 跨天偏移) 折算为绝对分钟数。

    >>> cradar_to_absolute_min(8, 30)
    510
    >>> cradar_to_absolute_min(23, 50, 0)
    1430
    >>> cradar_to_absolute_min(0, 5, 1)   # 次日 00:05
    1445
    """
    if not (0 <= hh <= 23):
        raise ValueError(f"hh out of range: {hh}")
    if not (0 <= mm <= 59):
        raise ValueError(f"mm out of range: {mm}")
    if day_offset < 0:
        raise ValueError(f"day_offset must be >= 0: {day_offset}")
    return hh * 60 + mm + day_offset * MIN_PER_DAY


def cradar_diff_min(dep_abs: int, arr_abs: int) -> int:
    """乘车耗时（分钟）。arr_abs 必须 >= dep_abs（调用方已用 day_offset 修正）。

    返回负数视为数据异常，由调用方过滤。
    """
    return arr_abs - dep_abs


def cradar_is_departed(dep_abs: int, now_abs: int) -> bool:
    """判断某班次是否已经发车（严格小于当前时刻即视为已发车）。

    恰好等于当前时刻（dep_abs == now_abs）视为【未发车】，仍可上车。
    """
    return dep_abs < now_abs


def cradar_format_duration(minutes: int) -> str:
    """把分钟数格式化为 ``Xh`` / ``XhYYm``，供归桶标签与 UI 摘要使用。"""
    if minutes < 0:
        return "-"
    h = minutes // 60
    m = minutes % 60
    return f"{h}h" if m == 0 else f"{h}h{m:02d}m"
