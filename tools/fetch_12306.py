#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""12306 计划时刻表抓取器（TASK-A01/A02）
------------------------------------------------------------------
思路与开源 12306 抓取脚本一致（如 12306-AutoBooking / train-query 一类）：
  1) 取车站名→电报码映射：https://www.12306.cn/index/script/otn/queryTrainInfo/station_name.js
  2) 按 日期+出发站+到达站 查余票/车次列表：/otn/leftTicket/queryZ 或 query（需要 cookie）
  3) 按车次+日期查经停时刻：/otn/queryTrainInfo/query?trainNo=...&date=...
现实约束（务必读）：
  * 12306 对数据中心 IP 普遍返回 403（有 WAF），GitHub Actions 的 IP 段同样会被挡。
    因此本脚本抓不到时**不会失败**，而是保留 data/timetable_snapshot.json，并在
    结果里写明 source=snapshot，CI 不会因此红。
  * 铁路“一日一图”，时刻随调图变化；抓取结果只作为计划时刻，晚点仍需 BFF 实时接口。
用法:
  python3 tools/fetch_12306.py --date 2026-12-18 --out data/timetable_raw.json
  python3 tools/fetch_12306.py --apply   # 把抓到的/快照里的时刻合并进 src/data/trains.py 的 RIDE 覆盖
"""
import argparse
import gzip
import http.cookiejar
import json
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SNAPSHOT = os.path.join(ROOT, 'data', 'timetable_snapshot.json')
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/120.0 Safari/537.36')
HEADERS = {'User-Agent': UA, 'Accept': '*/*', 'Accept-Language': 'zh-CN,zh;q=0.9',
           'Referer': 'https://www.12306.cn/index/'}
TIMEOUT = 12

_ctx = ssl.create_default_context()
_ctx.check_hostname = False
_ctx.verify_mode = ssl.CERT_NONE
_JAR = http.cookiejar.CookieJar()
_OP = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(_JAR),
                                  urllib.request.HTTPSHandler(context=_ctx))
_OP.addheaders = list(HEADERS.items())


def _get(url, retries=2, sleep=1.0):
    """GET，返回 (status, text)；403/超时/网络错误返回 (code, '')，绝不抛异常。"""
    last = 0
    for i in range(retries + 1):
        try:
            r = _OP.open(url, timeout=TIMEOUT)
            raw = r.read()
            if r.headers.get('Content-Encoding') == 'gzip':
                raw = gzip.decompress(raw)
            for enc in ('utf-8', 'gbk', 'gb18030'):
                try:
                    return r.status, raw.decode(enc)
                except UnicodeDecodeError:
                    continue
            return r.status, raw.decode('utf-8', 'ignore')
        except urllib.error.HTTPError as e:
            last = e.code
        except Exception:
            last = 0
        if i < retries:
            time.sleep(sleep * (i + 1))
    return last, ''


def warm_cookie():
    """先访问首页拿 JSESSIONID 等 cookie（开源脚本通行做法）。"""
    _get('https://www.12306.cn/index/', retries=1)
    _get('https://kyfw.12306.cn/otn/leftTicket/init', retries=1)
    return len(_JAR) > 0


def fetch_station_codes():
    """车站名→电报码。失败返回 {}。"""
    _, txt = _get('https://www.12306.cn/index/script/otn/queryTrainInfo/station_name.js')
    out = {}
    if not txt:
        return out
    # 形如 @bjb|北京北|VAP|beijingbei|bjb|0
    for name, code in re.findall(r'@[A-Za-z0-9]+\|([^|]+)\|([A-Z]{3})\|', txt):
        out.setdefault(name, code)
    return out


def fetch_trains(date, from_code, to_code):
    """查某天两站间车次列表。返回 [(train_no, start, arrive, duration)]，失败返回 []。"""
    url = ('https://kyfw.12306.cn/otn/leftTicket/queryZ?leftTicketDTO.train_date=%s'
           '&leftTicketDTO.from_station=%s&leftTicketDTO.to_station=%s&purpose_codes=ADULT' % (
               date, from_code, to_code))
    code, txt = _get(url)
    if code != 200 or not txt:
        return []
    try:
        data = json.loads(txt)
        rows = (data.get('data') or {}).get('result') or []
    except ValueError:
        return []
    out = []
    for row in rows:
        f = row.split('|')
        if len(f) < 12:
            continue
        out.append({'trainNo': f[3], 'start': f[8], 'arrive': f[9], 'duration': f[10]})
    return out


def fetch_stops(train_no, date):
    """按车次查经停时刻。train_no 为内部 train_no（以字母开头），失败返回 []。"""
    url = ('https://kyfw.12306.cn/otn/czxx/queryByTrainNo?train_no=%s'
           '&from_station_telecode=%%00&to_station_telecode=%%00&depart_date=%s' % (train_no, date))
    code, txt = _get(url)
    if code != 200 or not txt:
        return []
    try:
        return ((json.loads(txt).get('data') or {}).get('data')) or []
    except ValueError:
        return []


def load_snapshot():
    if os.path.exists(SNAPSHOT):
        try:
            with open(SNAPSHOT, encoding='utf-8') as f:
                return json.load(f)
        except (ValueError, OSError):
            pass
    return {'source': 'snapshot', 'generatedAt': None, 'stations': {}, 'updated': {}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--date', default=time.strftime('%Y-%m-%d'))
    ap.add_argument('--out', default=os.path.join(ROOT, 'data', 'timetable_raw.json'))
    ap.add_argument('--pairs', default='BJP:TJP,BJP:AOH,BJP:SHH,BJP:ENH,BJP:WHN,BJP:HZH,BJP:TXP')
    ap.add_argument('--apply', action='store_true', help='把抓取/快照时刻写回 data/derived_rides.json')
    a = ap.parse_args()

    res = {'source': 'snapshot', 'date': a.date, 'generatedAt': int(time.time()),
           'stationCodes': {}, 'trains': {}, 'note': ''}
    warm_cookie()
    codes = fetch_station_codes()
    res['stationCodes'] = {k: codes[k] for k in list(codes)[:0]}  # 不落全量码表，只记录命中
    got = 0
    if codes:
        res['source'] = '12306'
        for pair in [p for p in a.pairs.split(',') if p]:
            f, t = (pair.split(':') + [''])[:2]
            if not f or not t:
                continue
            rows = fetch_trains(a.date, f, t)
            if rows:
                got += len(rows)
                res['trains'].setdefault('%s-%s' % (f, t), rows)
            time.sleep(0.4)
    if got == 0:
        snap = load_snapshot()
        res['source'] = 'snapshot'
        res['trains'] = snap.get('updated', {})
        res['note'] = ('12306 直连被拒（WAF/403 或网络不可达），保留快照；'
                       'CI 不失败。要更新数据请在有访问权限的环境运行本脚本或手工维护快照。')
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, 'w', encoding='utf-8') as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    print('fetch_12306: source=%s trains=%d -> %s' % (res['source'], got, a.out))
    if res['note']:
        print('note:', res['note'])
    if a.apply:
        # 只输出“最短乘车时长”覆盖表，不直接改源码（避免抓取异常污染仓库）
        rides = {}
        for k, rows in (res.get('trains') or {}).items():
            best = None
            for r in rows:
                try:
                    h, m = divmod(int(str(r.get('duration', '').replace(':', '') or 0)), 100)
                except ValueError:
                    continue
                v = h * 60 + m
                if v > 0 and (best is None or v < best):
                    best = v
            if best:
                rides[k] = best
        p = os.path.join(ROOT, 'data', 'derived_rides.json')
        with open(p, 'w', encoding='utf-8') as f:
            json.dump({'source': res['source'], 'date': a.date, 'rides': rides}, f,
                      ensure_ascii=False, indent=1)
        print('derived rides ->', p, len(rides))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
