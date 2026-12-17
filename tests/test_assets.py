# -*- coding: utf-8 -*-
"""T-DATA / 前端资源冒烟测试：pack 构建、schema 合并、前端文件存在性与关键约束。"""
import os
import sys
import json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.data.cradar_pack import build_pack, merge_incremental, pack_sha256, SCHEMA_VERSION

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_build_pack_has_schema_version():
    p = build_pack()
    assert p["schemaVersion"] == SCHEMA_VERSION
    assert "stations" in p and len(p["stations"]) >= 10
    assert pack_sha256(p).startswith("sha256-")


def test_merge_incompatible_schema_returns_none():
    local = {"schemaVersion": "1.6.8", "stations": []}
    delta = {"schemaVersion": "1.6.9", "stations": []}
    assert merge_incremental(local, delta) is None  # 不兼容放弃合并(DR-17)


def test_merge_compatible_schema_ok():
    local = {"schemaVersion": SCHEMA_VERSION, "stations": [{"a": 1}]}
    delta = {"schemaVersion": SCHEMA_VERSION, "stations": [{"a": 2}], "generatedAt": 123}
    m = merge_incremental(local, delta)
    assert m is not None and m["stations"] == [{"a": 2}]


def test_frontend_files_exist():
    for rel in ["web/index.html", "web/js/radarring.js", "web/js/mock_adapter.js", "web/sw.js"]:
        assert os.path.exists(os.path.join(ROOT, rel)), rel


def test_index_wires_mock_adapter():
    html = open(os.path.join(ROOT, "web/index.html"), encoding="utf-8").read()
    assert "mock_adapter.js" in html                    # TASK-E00 引入 mock
    assert "CRadarQueryTicket" in html                  # DR-12 余票手动刷新


def test_mock_adapter_contract():
    src = open(os.path.join(ROOT, "web/js/mock_adapter.js"), encoding="utf-8").read()
    assert "/cradar/ticket" in src and "/cradar/gate" in src and "/cradar/timetable" in src  # DR-29 三接口
    assert "RATE_LIMITED" in src and "UPSTREAM_ERROR" in src                                   # 429/503 错误码
    assert "DELAY_WINDOW_MIN = 180" in src                                                    # DR-27 3h 窗口
    assert "PRESALE_DAYS" in src                                                              # DR-30 预售期


def test_sw_has_no_skipwaiting_on_install():
    src = open(os.path.join(ROOT, "web/sw.js"), encoding="utf-8").read()
    # install 阶段不得直接调用 self.skipWaiting()；只能在 SKIP_WAITING 消息里执行
    import re
    install_block = src.split("addEventListener('install'")[1].split("});")[0]
    install_code = "\n".join(l for l in install_block.splitlines() if not l.strip().startswith("//"))
    assert not re.search(r"self\.skipWaiting\s*\(", install_code)
    assert "SKIP_WAITING" in src


def test_index_has_mode_toggle_and_summary():
    html = open(os.path.join(ROOT, "web/index.html"), encoding="utf-8").read()
    assert "最快到达" in html and "最短行程" in html      # DR-13
    assert "当前筛选" in html                              # DR-20 滑块摘要
    assert "浏览器已清除本地离线数据包" in html            # DR-26
    assert "检测到数据新版本" in html                      # DR-28
