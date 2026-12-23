/* CRadar 车次 / 余票 / 检票口 模块
 * 数据来源：
 *  - 时刻：web/data/cradar-stations.json 的 trains（内置计划时刻样例）
 *  - 余票/检票口：优先 BFF（CRadarGW），无 BFF 时显示“需官方数据”，不编造
 * 所有函数挂 window，供 index.html 调用。
 */
(function () {
  function PACK(){ return window.CRADAR_TRAINS || []; }
  function ST(){ return window.STATIONS || []; }
  function OR(){ return window.ORIGIN || {}; }
  function OFF(){ return window.CRadarOffline || null; }

  function pad(n) { return String(n).padStart(2, '0'); }
  function hhmm(m) { if(typeof m==='string')return m; m = ((m % 1440) + 1440) % 1440; return pad(Math.floor(m / 60)) + ':' + pad(m % 60); }
  function stName(id) { var A=ST(); for (var i = 0; i < A.length; i++) if (A[i].stationId === id) return A[i].station; var o=OFF(); return o?o.nameOf(id):id; }
  function stCity(id) { var A=ST(); for (var i = 0; i < A.length; i++) if (A[i].stationId === id) return A[i].city; return ''; }
  function dur(a, b) { var d = b - a; if (d < 0) d += 1440; return d; }
  function toMin(s){ if(typeof s==='number')return s; if(!s)return 0; var p=s.split(':'); return (parseInt(p[0],10)||0)*60+(parseInt(p[1],10)||0); }

  /* 站名 → 电报码（优先离线别名表，兼容旧 stationId） */
  function codeOf(nameOrId){
    var o=OFF();
    if(o && o.ready){
      var c=null;
      o.code(nameOrId).then(function(x){c=x;});
    }
    var A=ST(); for(var i=0;i<A.length;i++){ if(A[i].stationId===nameOrId||A[i].station===nameOrId) return A[i].stationId; }
    return nameOrId;
  }

  /* 直达车次：优先离线内置（CRadarOffline），回退旧 PACK 时刻表 */
  function listTrains(fromId, toId, depMin, cb){
    fromId = fromId || (OR().stationId || 'BJP');
    var o=OFF();
    if(o && o.trains){
      var after = (depMin!=null&&depMin>=0)? depMin : null;
      return o.trains(fromId, toId, null, after).then(function(list){
        if(list && list.length) return { list:list, passed:0, src:'offline' };
        return legacy(fromId,toId,depMin);
      });
    }
    return Promise.resolve(legacy(fromId,toId,depMin));
  }
  function legacy(fromId,toId,depMin){
    var out=[];
    PACK().forEach(function(t){
      if(t.from!==fromId)return;
      var a=toMin(t.dep), b=t.stops&&t.stops[toId];
      if(b==null)return; b=toMin(b);
      out.push({no:t.no,from:fromId,to:toId,dep:a,arr:b,dur:dur(a,b),_real:false});
    });
    out.sort(function(x,y){return x.dep-y.dep;});
    if(depMin!=null&&depMin>=0){var f=out.filter(function(t){return t.dep>=depMin;}); if(f.length)return{list:f,passed:out.length-f.length,src:'pack'};}
    return {list:out,passed:0,src:'pack'};
  }

  function bff() { return (window.CRadarGW && window.CRadarGW.base) || ''; }
  function hasBFF() { return !!bff() && !!(window.CRadarGW && window.CRadarGW.online); }

  /* 电报码（12306 用），离线表没有时回退站名 */
  function tele(codeOrName){
    var o=OFF();
    if(o && (o.alias||0)) {}
    return codeOrName;
  }
  function name2tele(n){ var o=OFF(); if(o&&o.code){ var r=null; o.code(n).then(function(x){r=x;}); return r||n; } return n; }

  /* 手动查余票：打开 12306 查票页（不抓取、不代理） */
  function queryTicket(no, date, f, t, cb){
    var o=OFF(), A=ST();
    var fn=stName(f), tn=stName(t);
    var fc=null, tc=null;
    (o&&o.code?o.code(fn):Promise.resolve(null)).then(function(a){
      fc=a||f; return (o&&o.code?o.code(tn):Promise.resolve(null));
    }).then(function(b){
      tc=b||t;
      if(o&&o.openTicket12306) o.openTicket12306(fn,tn,date,fc,tc);
      else global.open('https://kyfw.12306.cn/otn/leftTicket/init','_blank','noopener');
      cb&&cb({ok:true,manual:true,text:'已打开 12306 查票页，请手动查询余票'});
    }).catch(function(){ 
      global.open('https://kyfw.12306.cn/otn/leftTicket/init','_blank','noopener');
      cb&&cb({ok:true,manual:true,text:'已打开 12306 查票页'});
    });
  }

  /* 手动查检票口：打开 12306 车站大屏 */
  function queryGate(no, date, st, cb){
    var o=OFF();
    if(o&&o.openBoard12306) o.openBoard12306(stName(st));
    global.open('https://www.12306.cn/index/','_blank','noopener');
    cb&&cb({ok:true,manual:true,text:'已打开 12306，请在「车站大屏」查检票口'});
  }

  window.CRadarTrains = {
    listTrains: listTrains, hhmm: hhmm, dur: dur, stName: stName, stCity: stCity,
    queryTicket: queryTicket, queryGate: queryGate, hasBFF: hasBFF, codeOf: codeOf
  };
})();

/* ===== 真实数据源：BFF 优先 ===== */
(function(){
  function bff(){try{return (localStorage.getItem('cradar:bffUrl')||'').replace(/\/$/,'');}catch(e){return '';}}
  window.CRadarTrains=window.CRadarTrains||{};
  window.CRadarTrains.fetchReal=function(from,to,date){
    var base=bff(); if(!base)return Promise.reject('no-bff');
    return fetch(base+'/api/trains?from='+encodeURIComponent(from)+'&to='+encodeURIComponent(to)+'&date='+(date||''))
      .then(function(r){return r.json();})
      .then(function(j){ if(j&&j.list)return j.list; throw new Error(j&&j.error||'empty'); });
  };
  window.CRadarBoard=window.CRadarBoard||{};
  window.CRadarBoard.fetchReal=function(station,trainNo,date){
    var base=bff(); if(!base)return Promise.reject('no-bff');
    return fetch(base+'/api/board?station='+encodeURIComponent(station)+(trainNo?'&train_no='+encodeURIComponent(trainNo):'')+(date?'&date='+date:''))
      .then(function(r){return r.json();});
  };
})();
