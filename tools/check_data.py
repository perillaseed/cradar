# -*- coding: utf-8 -*-
"""
CRadar 离线数据体检脚本 (check_data.py)

用途：检查 cradar_offline.json 是否有会导致页面白屏/卡死的脏数据，
      并可选导出一份清理后的文件 cradar_offline.clean.json。

为什么需要：
  - 前端 toMin(time) 直接对 time 做 .slice()，只要某站 time 为 null/缺失/非字符串
    -> 抛异常 -> 车次筛选整段崩溃 -> 页面白屏（表现像“卡死”）。
  - 雷达投影直接用 lng/lat 计算，若为字符串/null -> NaN -> 车站画不出。
  - stops 非数组 / 为空、引用了不存在的车站编码、重复车次、文件被截断或编码错误，
    都会让页面异常或渲染异常。

用法（在仓库根目录，例如 E:\\cradar）：
    python tools\\check_data.py                      # 体检默认路径 web/data/cradar_offline.json
    python tools\\check_data.py <path-to-json>       # 体检指定文件
    python tools\\check_data.py --fix                # 体检并导出清理版 *.clean.json
    python tools\\check_data.py <path> --fix

只读体检，不改原文件；--fix 另外写出 *.clean.json，不覆盖原文件。
"""
import io
import json
import math
import os
import re
import sys

TIME_RE = re.compile(r'^\d{4}$')   # 合法时刻：4 位数字，如 0700 / 0813；"----" 视为未知

def is_num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)

def load(path):
    """读文件并解析 JSON，区分“编码错/截断/结构错”三类失败。"""
    raw = None
    try:
        with io.open(path, 'rb') as f:
            raw = f.read()
    except Exception as e:
        return None, u'文件读不出来: %s' % e
    # BOM 处理
    if raw[:3] == b'\xef\xbb\xbf':
        raw = raw[3:]
    try:
        txt = raw.decode('utf-8')
    except UnicodeDecodeError as e:
        return None, u'文件不是合法 UTF-8（可能写坏了/被截断）: %s' % e
    try:
        return json.loads(txt), None
    except Exception as e:
        return None, u'JSON 解析失败（文件很可能被写坏/写了一半）: %s' % e

def check(d):
    """返回 (errors, warns, stats, cleaned)。cleaned 仅当能修则修、不能修则剔除。"""
    errors, warns = [], []
    if not isinstance(d, dict):
        return [u'顶层不是对象(dict)'], [], {}, None

    stations = d.get('stations') or []
    stations_all = d.get('stations_all') or []
    trains = d.get('trains') or []

    # ---- 车站 ----
    bad_station = 0
    codes = set()
    for L in (stations, stations_all):
        for s in L:
            if not isinstance(s, dict):
                bad_station += 1; continue
            code = s.get('code'); name = s.get('name')
            if not code or not isinstance(code, str):
                bad_station += 1; continue
            codes.add(code)
            lat, lng = s.get('lat'), s.get('lng')
            # 有坐标的站必须是有限数字，否则雷达投影出 NaN
            if (lat is not None and not is_num(lat)) or (lng is not None and not is_num(lng)):
                warns.append(u'车站 %s(%s) 坐标非数字: lat=%r lng=%r' % (name, code, lat, lng))
            elif is_num(lat) and is_num(lng):
                if not (-90 <= lat <= 90 and -180 <= lng <= 180):
                    warns.append(u'车站 %s(%s) 坐标越界: %s,%s' % (name, code, lat, lng))
    if bad_station:
        errors.append(u'有 %d 个车站记录结构损坏（非对象或缺 code）' % bad_station)

    # ---- 车次 ----
    n_train_bad = 0          # 结构坏到必须剔除
    n_time_bad = 0           # time 异常（会导致 toMin 抛异常 -> 白屏）
    n_stop_bad = 0           # stops 非数组/为空
    n_ref_missing = 0        # stops 引用了库里没有的电报码
    seen = {}
    dup = 0
    clean_trains = []

    for t in trains:
        if not isinstance(t, dict):
            n_train_bad += 1; continue
        no = t.get('train_no')
        stops = t.get('stops')
        if not no or not isinstance(no, str):
            n_train_bad += 1; continue
        if not isinstance(stops, list) or len(stops) == 0:
            n_stop_bad += 1; continue  # 无经停 -> 这条车次没意义，剔除
        # 重复车次号
        if no in seen:
            dup += 1
        seen[no] = seen.get(no, 0) + 1
        # 校验每个 stop
        ok = True
        newstops = []
        for idx, st in enumerate(stops):
            if not isinstance(st, dict):
                ok = False; break
            code = st.get('code'); tm = st.get('time')
            if not code or not isinstance(code, str):
                ok = False; break
            if code not in codes:
                n_ref_missing += 1
            # time 必须是 4 位数字或 "----"；非字符串会让前端 .slice 崩溃
            if tm is None or not isinstance(tm, str):
                n_time_bad += 1; ok = False; break
            if not TIME_RE.match(tm) and tm != '----':
                n_time_bad += 1; ok = False; break
            newstops.append({'code': code, 'time': tm})
        if not ok:
            continue  # 这条车次有致命字段问题，剔除出清理版
        # 用清理后的 stops 重建，保证 from/to 也在
        t2 = dict(t)
        t2['stops'] = newstops
        if not t2.get('from'): t2['from'] = newstops[0]['code']
        if not t2.get('to'):   t2['to']   = newstops[-1]['code']
        clean_trains.append(t2)

    if n_train_bad: errors.append(u'%d 趟车记录结构损坏（非对象/缺 train_no）' % n_train_bad)
    if n_stop_bad:  errors.append(u'%d 趟车 stops 为空或非数组' % n_stop_bad)
    if n_time_bad:  errors.append(u'%d 趟车含非法 time（会导致页面白屏的头号嫌疑）' % n_time_bad)
    if dup:         warns.append(u'存在 %d 个重复车次号（不影响运行，但会重复显示）' % dup)
    if n_ref_missing: warns.append(u'有 %d 处经停引用了库里不存在的电报码（该车次会算不出经停）' % n_ref_missing)

    stats = {
        u'车站(stations)': len(stations),
        u'车站(stations_all)': len(stations_all),
        u'车次总数': len(trains),
        u'可保留车次(清理后)': len(clean_trains),
        u'被剔除车次': len(trains) - len(clean_trains),
    }
    cleaned = None
    if isinstance(d, dict):
        cleaned = dict(d)
        cleaned['trains'] = clean_trains
    return errors, warns, stats, cleaned

def main():
    args = [a for a in sys.argv[1:]]
    do_fix = '--fix' in args
    args = [a for a in args if a != '--fix']
    if args:
        path = args[0]
    else:
        here = os.path.dirname(os.path.abspath(__file__))
        # 默认：仓库根/web/data/cradar_offline.json
        path = os.path.normpath(os.path.join(here, '..', 'web', 'data', 'cradar_offline.json'))

    print(u'== 体检文件: %s' % path)
    if not os.path.exists(path):
        print(u'!! 找不到文件。请把你本地合并后的 cradar_offline.json 路径传给它：')
        print(u'   python tools\\check_data.py E:\\cradar\\web\\data\\cradar_offline.json')
        return 2

    d, err = load(path)
    if err:
        print(u'!! 致命：%s' % err)
        print(u'   -> 这几乎就是页面卡死/白屏的原因：数据文件本身坏了。')
        print(u'   -> 解决办法：删掉它，重新合并一次 fetch_full.py。')
        return 1

    errors, warns, stats, cleaned = check(d)

    print(u'\n---- 统计 ----')
    for k, v in stats.items():
        print(u'  %s: %s' % (k, v))

    print(u'\n---- 致命问题(会导致白屏/卡死) ----')
    if errors:
        for e in errors:
            print(u'  [X] %s' % e)
    else:
        print(u'  （无）')

    print(u'\n---- 警告(不致命，建议修) ----')
    if warns:
        # 警告可能很多，只列前 20 条
        for w in warns[:20]:
            print(u'  [!] %s' % w)
        if len(warns) > 20:
            print(u'  ... 另有 %d 条警告未列出' % (len(warns) - 20))
    else:
        print(u'  （无）')

    if do_fix and cleaned is not None:
        out = os.path.splitext(path)[0] + u'.clean.json'
        # 用 UTF-8、ensure_ascii=False 写出，避免二次写坏
        with io.open(out, 'w', encoding='utf-8') as f:
            json.dump(cleaned, f, ensure_ascii=False)
        print(u'\n== 已写出清理版: %s' % out)
        print(u'   确认无误后，把它改名覆盖回 cradar_offline.json（web/data 和 docs/data 都要）。')

    print(u'\n== 结论：%s' % (u'数据有问题，需处理' if errors else u'未发现致命问题；若仍白屏，请开F12看Console报错'))
    return 0

if __name__ == '__main__':
    sys.exit(main())
