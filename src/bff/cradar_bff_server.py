# -*- coding: utf-8 -*-
"""
CRadar BFF HTTP 服务 (TASK-E01) —— 零依赖 http.server 包装。
把 cradar_bff.CRadarBFF 挂成真实 HTTP 端点：
    GET /cradar/timetable?stationId=&date=&depInMin=
    GET /cradar/ticket?stationId=&date=
    GET /cradar/gate?stationId=
    GET /cradar/health
sw.js / 前端在 CRadarMock.enabled=false 时，fetch 到本网关。
生产可换云函数/ASGI，逻辑层(cradar_bff)不变。
"""
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

from .cradar_bff import CRadarBFF

BFF = CRadarBFF()


class _Handler(BaseHTTPRequestHandler):
    def _send(self, status, body):
        raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        # 频控/契约：不缓存动态数据
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        u = urlparse(self.path)
        path = u.path
        params = {k: v[0] for k, v in parse_qs(u.query).items()}
        if path.endswith("/cradar/health"):
            return self._send(200, {"code": 200, "data": {"status": "ok"}, "error": None})
        ip = self.client_address[0] if self.client_address else "127.0.0.1"
        status, body = BFF.handle(path, params, ip=ip)
        self._send(status, body)

    def log_message(self, *args):
        pass  # 静默，测试友好


def run(host="0.0.0.0", port=int(os.environ.get("CRADAR_BFF_PORT", "8091"))):
    srv = ThreadingHTTPServer((host, port), _Handler)
    srv.serve_forever()


if __name__ == "__main__":
    run()
