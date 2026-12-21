/* CRadar 前端统一配置（单一配置源）
 * 必须与仓库根 cradar_config.json 保持一致；tests/test_config_parity.js 自动校验。
 * 绑定需求：DR-16（半径映射）、DR-21（内存阈值）、DR-24（LOD）、DR-14（归桶）。 */
(function (global) {
  var CONFIG = {
    ring: { basePx: 60.0, pxPerHour: 60.0, maxHours: 8,
      _formula: "radiusPx(h)=basePx+(h-1)*pxPerHour" },
    bucket: { stepMin: 60, maxMin: 480,
      labels: ["<=1h", "2h", "3h", "4h", "6h", "8h"],
      maxMinList: [60, 120, 180, 240, 360, 480] },
    memory: { softMb: 64, hardMb: 160 },
    lod: { clusterBelowZoom: 11, canvasBelowZoom: 13, turfTolerance: 0.01 },
    delay: { realtimeWindowHours: 3 }
  };
  // 时长(分钟)->像素半径，与 Python cradar_ring_radius_px 同公式
  function ringRadiusPx(min) {
    var h = min / 60;
    return CONFIG.ring.basePx + (h - 1) * CONFIG.ring.pxPerHour;
  }
  global.CRadarConfig = CONFIG;
  global.CRadarRingRadiusPx = ringRadiusPx;
})(typeof window !== "undefined" ? window : globalThis);
