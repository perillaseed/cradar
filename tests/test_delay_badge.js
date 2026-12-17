// 晚点角标渲染规则测试 (DR-27)
const { cradarDelayBadge } = require('../web/js/radarring.js');
let pass = 0, fail = 0;
function eq(got, want, msg) { if (got === want) { pass++; } else { fail++; console.log('FAIL', msg, 'got:', got, 'want:', want); } }

eq(cradarDelayBadge({ delay_min: 15, delay_source: 'LIVE' }), '晚点15分', 'LIVE 显示晚点X分');
eq(cradarDelayBadge({ delay_min: 22, delay_source: 'PRECURSOR', delay_approx: true }), '约晚22分·仅供参考', '前站推算标注仅供参考');
eq(cradarDelayBadge({ delay_min: 8, delay_approx: true }), '约晚8分·仅供参考', 'approx 兜底');
eq(cradarDelayBadge({ delay_min: 0, delay_source: 'SCHEDULE' }), '', '计划时刻不显示');
eq(cradarDelayBadge({ delay_source: 'SCHEDULE' }), '', '无晚点字段不显示');
eq(cradarDelayBadge(null), '', '空入参不显示');
eq(cradarDelayBadge({ delay_min: 5, delay_source: 'SCHEDULE', delay_degraded: true }), '', '降级计划不显示(按计划)');

console.log(`delay badge: ${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
