# -*- coding: utf-8 -*-
"""
晚点叠加模块  (TASK-B02, 绑定 DR-27 / DR-11)
------------------------------------------------------------------------------
12306 正晚点接口的硬约束（评审#3、二次评审#3）：
* 只开放【未来 3 小时(=180min)】范围内的列车晚点，查不到远期预售期的晚点。
* 超过 3h 的当天车次：改用【前站晚点跟踪】近似——用该车次在其前方已发车站
  产生的晚点，推算到本源站出发时的预计晚点（这里做保守近似：前站晚点原样
  透传，UI 标注“晚点仅供推算参考”，不当真值）。
* 接口超时 / 403 / 429 / 任何异常 -> delay_min=None -> 降级回计划时刻，
  **绝不阻塞等时圈计算**（compute 永远能出结果）。

本模块是纯函数层：不发起网络请求，只负责“给定 BFF/联网层取到的晚点信息，
如何叠加到计划时刻上”。网络取数在 BFF(mock_adapter / E 组)完成。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

DELAY_WINDOW_MIN = 180  # 12306 正晚点仅未来 3h

# 晚点来源枚举（供 UI 标注）
SRC_LIVE = "LIVE"            # 3h 内实时晚点
SRC_PRECURSOR = "PRECURSOR"  # >3h 前站推算（近似，需标注“仅供参考”）
SRC_SCHEDULE = "SCHEDULE"    # 降级回计划时刻（无晚点/接口失败）


@dataclass
class DelayDecision:
    delay_min: int                 # 叠加到计划时刻的晚点分钟（>=0；降级为 0）
    source: str                    # SRC_LIVE / SRC_PRECURSOR / SRC_SCHEDULE
    approximated: bool             # 是否为推算值（前站推算=True；实时/计划=False）
    degraded: bool                 # 是否因接口失败降级（True 时 delay_min=0）


def classify_window(dep_abs: int, now_abs: int) -> str:
    """判断某发车时刻落在哪个晚点窗口。

    返回 'PAST'(已发) / 'LIVE'(未来 0~180min) / 'FUTURE'(>180min)。
    """
    delta = dep_abs - now_abs
    if delta < 0:
        return "PAST"
    if delta <= DELAY_WINDOW_MIN:
        return "LIVE"
    return "FUTURE"


def resolve_delay(dep_abs: int, now_abs: int,
                  live_delay: Optional[int] = None,
                  precursor_delay: Optional[int] = None) -> DelayDecision:
    """决定叠加到该班次的晚点。

    参数
    ----
    dep_abs          : 计划发车绝对分钟
    now_abs          : 当前绝对分钟
    live_delay       : 联网层在 3h 窗口内取到的实时晚点；None 表示取不到(超时/403/429)
    precursor_delay  : >3h 时前站跟踪推算出的晚点；None 表示无前站信息

    规则（DR-27）
    ------------
    * 已发(PAST)            -> 计划时刻，delay=0, SCHEDULE
    * 未来 3h 内(LIVE)
        - 取到 live_delay    -> 用实时晚点, LIVE, 非近似
        - 取不到(None)       -> 降级计划, delay=0, SCHEDULE, degraded=True
    * 超过 3h(FUTURE)
        - 有 precursor_delay -> 用前站推算, PRECURSOR, approximated=True
        - 无 precursor_delay -> 降级计划, delay=0, SCHEDULE, degraded=True
    """
    win = classify_window(dep_abs, now_abs)
    if win == "PAST":
        return DelayDecision(0, SRC_SCHEDULE, False, False)
    if win == "LIVE":
        if live_delay is not None and live_delay >= 0:
            return DelayDecision(int(live_delay), SRC_LIVE, False, False)
        return DelayDecision(0, SRC_SCHEDULE, False, True)   # 接口失败降级
    # FUTURE (>3h)
    if precursor_delay is not None and precursor_delay >= 0:
        return DelayDecision(int(precursor_delay), SRC_PRECURSOR, True, False)
    return DelayDecision(0, SRC_SCHEDULE, False, True)


def apply_delay_to_departure(dep_abs: int, now_abs: int,
                             live_delay: Optional[int] = None,
                             precursor_delay: Optional[int] = None) -> tuple:
    """返回 (实际发车绝对分钟, DelayDecision)。实际发车 = 计划 + 晚点。"""
    d = resolve_delay(dep_abs, now_abs, live_delay, precursor_delay)
    return dep_abs + d.delay_min, d
