/* CRadar 离线基础数据：车站 / 车次（图定计划时刻）/ 区段里程
 * 不依赖任何后端；余票、检票口由用户手动查 12306。 */
(function(global){
  var DATA=null, LOADING=null;
  function load(){
    if(DATA) return Promise.resolve(DATA);
    if(LOADING) return LOADING;
    LOADING=fetch('data/cradar_offline.json',{cache:'force-cache'})
      .then(function(r){return r.json();})
      .then(function(j){ DATA=j; return j; })
      .catch(function(e){ DATA={stations:[],alias:{},trains:[],seg_km:{}}; return DATA; });
    return LOADING;
  }
  function hhmm(t){ return (t|0); }
  function toMin(s){ var h=parseInt(s.slice(0,2),10), m=parseInt(s.slice(2,4),10); return h*60+m; }
  function fmt(min){ min=((min%1440)+1440)%1440; var h=Math.floor(min/60), m=min%60;
    return (h<10?'0':'')+h+':'+(m<10?'0':'')+m; }

  var API={
    ready:load,
    stations:function(){ return load().then(function(d){return d.stations||[];}); },
    // 站名 -> 电报码（支持别名）
    code:function(name){ return load().then(function(d){ return (d.alias||{})[name] || null; }); },
    // 搜索：名称 / 拼音首字母
    search:function(kw){
      kw=(kw||'').trim().toLowerCase();
      return load().then(function(d){
        var all=d.stations_all||d.stations||[];
        if(!kw) return (d.stations||[]).slice(0,20);
        var exact=[],prefix=[],pyHit=[],contains=[];
        all.forEach(function(s){
          var nm=(s.name||'').toLowerCase(), sp=(s.py||''), pf=(s.pyfull||'').toLowerCase();
          if(nm===kw) exact.push(s);
          else if(nm.indexOf(kw)===0) prefix.push(s);
          else if(sp.indexOf(kw)===0||pf.indexOf(kw)===0) pyHit.push(s);
          else if(nm.indexOf(kw)>=0) contains.push(s);
        });
        function rank(a,b){ return (b.lng!==null&&b.lng!==undefined?1:0)-(a.lng!==null&&a.lng!==undefined?1:0); }
        [exact,prefix,pyHit,contains].forEach(function(a){a.sort(rank);});
        return exact.concat(prefix,pyHit,contains).slice(0,30).map(function(s){
          return {code:s.code,name:s.name,py:s.py,lng:s.lng,lat:s.lat,lines:s.lines||[],
                  hasCoord:(s.lng!==null&&s.lng!==undefined)};
        });
      });
    },
    // 两站间直达车次（按出发时刻过滤已发车）
    trains:function(fromCode,toCode,date,afterMin){
      return load().then(function(d){
        var out=[];
        (d.trains||[]).forEach(function(t){
          var fi=-1,ti=-1;
          t.stops.forEach(function(s,i){ if(s.code===fromCode&&fi<0)fi=i; if(s.code===toCode)ti=i; });
          if(fi>=0&&ti>fi){
            var dep=toMin(t.stops[fi].time), arr=toMin(t.stops[ti].time);
            if(arr<dep) arr+=1440;
            out.push({no:t.train_no,from:fromCode,to:toCode,
              dep:fmt(dep),arr:fmt(arr),dur:arr-dep,
              depMin:dep,arrMin:arr,model:t.model,family:t.family,
              fromName:API.nameOf(fromCode),toName:API.nameOf(toCode),
              stops:t.stops.length,_real:true});
          }
        });
        out.sort(function(a,b){return a.depMin-b.depMin;});
        if(afterMin!==undefined&&afterMin!==null) out=out.filter(function(x){return x.depMin>=afterMin;});
        return out;
      });
    },
    nameOf:function(code){ var d=DATA||{}; var L=d.stations_all||d.stations||[];
      var s=L.filter(function(x){return x.code===code;})[0]; return s?s.name:code; },
    coordOf:function(code){ var d=DATA||{}; var L=d.stations_all||d.stations||[];
      var s=L.filter(function(x){return x.code===code;})[0]; return s&&s.lng!=null?[s.lng,s.lat]:null; },
    isFull:function(){ return !!(DATA&&DATA.trainsFull); },
    dist:function(a,b){ var d=DATA||{}; var k=a+'>'+b; return (d.seg_km||{})[k]||null; },
    // 手动查询入口：打开 12306 官网查余票 / 大屏查检票口（不抓取、不代理）
    openTicket12306:function(fromName,toName,date){
      var u='https://kyfw.12306.cn/otn/leftTicket/init?linktypeid=dc&fs='+encodeURIComponent((fromName||'')+'%2C'+(arguments[3]||''))
        +'&ts='+encodeURIComponent((toName||'')+'%2C'+(arguments[4]||''))+'&date='+(date||'');
      global.open(u,'_blank','noopener');
    },
    openBoard12306:function(stationName){
      global.open('https://www.12306.cn/index/','_blank','noopener');
    }
  };
  global.CRadarOffline=API;
})(window);
