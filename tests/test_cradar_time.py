# -*- coding: utf-8 -*-
"""TASK-B00 时间工具单元测试 —— 覆盖跨天 / 0 点边界 / 已发车过滤 (FR-ISO-02/04)。"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from src.core.cradar_time import (
    cradar_to_absolute_min, cradar_diff_min, cradar_is_departed, cradar_format_duration,
)


def test_to_absolute_min_basic():
    assert cradar_to_absolute_min(0, 0) == 0
    assert cradar_to_absolute_min(8, 30) == 510
    assert cradar_to_absolute_min(23, 59) == 1439


def test_to_absolute_min_cross_day_zero_boundary():
    # 0 点边界：次日 00:00 = 1440，次日 00:05 = 1445
    assert cradar_to_absolute_min(0, 0, 1) == 1440
    assert cradar_to_absolute_min(0, 5, 1) == 1445
    assert cradar_to_absolute_min(0, 0, 2) == 2880


def test_to_absolute_min_invalid():
    with pytest.raises(ValueError):
        cradar_to_absolute_min(24, 0)
    with pytest.raises(ValueError):
        cradar_to_absolute_min(8, 60)
    with pytest.raises(ValueError):
        cradar_to_absolute_min(8, 0, -1)


def test_diff_min():
    assert cradar_diff_min(480, 600) == 120
    # 跨天：23:50 -> 次日 00:10 = 20min
    dep = cradar_to_absolute_min(23, 50, 0)
    arr = cradar_to_absolute_min(0, 10, 1)
    assert cradar_diff_min(dep, arr) == 20


def test_is_departed_strict():
    # 严格小于当前时刻才算已发车；相等视为未发车
    assert cradar_is_departed(499, 500) is True
    assert cradar_is_departed(500, 500) is False
    assert cradar_is_departed(501, 500) is False


def test_format_duration():
    assert cradar_format_duration(60) == "1h"
    assert cradar_format_duration(61) == "1h01m"
    assert cradar_format_duration(121) == "2h01m"
    assert cradar_format_duration(-1) == "-"
