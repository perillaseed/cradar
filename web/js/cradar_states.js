/* CRadar P-08 空态/错误态（DR-21 五态） */
(function(){
  var S={
    EMPTY:      {icon:'🛰',title:'暂无可达车站',desc:'试试放宽时长区间',act:'重置筛选'},
    OFFLINE:    {icon:'📴',title:'离线模式',desc:'使用本地计划时刻，未含晚点',act:'重试'},
    TIMEOUT:    {icon:'⏳',title:'请求超时',desc:'已降级为计划时刻',act:'重试'},
    RATE_LIMIT: {icon:'🚦',title:'查询太频繁',desc:'请稍后再试（DR-12 429 降级）',act:''},
    MEM_LOW:    {icon:'⚠️',title:'内存不足',desc:'清理缓存或切雷达圈轻量模式',act:'清理缓存'}
  };
  function show(el,type,onAction){
    if(typeof el==='string')el=document.getElementById(el);
    if(!el)return;
    var c=S[type]||S.EMPTY;
    el.innerHTML='<div style="text-align:center;padding:26px 14px;color:#8A998F">'
      +'<div style="font-size:36px;margin-bottom:8px">'+c.icon+'</div>'
      +'<div style="font-size:13px;font-weight:600;color:#0F3D2E">'+c.title+'</div>'
      +'<div style="font-size:10px;margin-top:5px;line-height:1.5">'+c.desc+'</div>'
      +(c.act?'<button style="margin-top:11px;background:#3E8E4E;color:#fff;border:0;border-radius:7px;padding:6px 14px;font-size:11px;cursor:pointer">'+c.act+'</button>':'')
      +'</div>';
    el.style.display='block';
    var b=el.querySelector('button');
    if(b&&typeof onAction==='function')b.onclick=onAction;
  }
  function hide(el){if(typeof el==='string')el=document.getElementById(el);if(el){el.style.display='none';el.innerHTML='';}}
  /* 依据环境判定当前态：返回 TIMEOUT/OFFLINE 或 null */
  function detect(){
    if(!navigator.onLine)return'OFFLINE';
    return null;
  }
  window.CRadarStates={show:show,hide:hide,detect:detect,STATES:S};
})();
