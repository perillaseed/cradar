const pup=require('puppeteer-core');const exe='/usr/bin/google-chrome';
(async()=>{const b=await pup.launch({executablePath:exe,args:['--no-sandbox'],headless:'new'});
const c=b.createBrowserContext?await b.createBrowserContext():b;const errs=[];
const p1=await c.newPage();p1.on('pageerror',e=>errs.push('p1 '+e.message));
const p2=await c.newPage();p2.on('pageerror',e=>errs.push('p2 '+e.message));
await p1.goto('http://localhost:8099/index.html',{waitUntil:'load'});await new Promise(r=>setTimeout(r,1500));
await p2.goto('http://localhost:8099/index.html',{waitUntil:'load'});await new Promise(r=>setTimeout(r,1500));
console.log('p2 ctrl',await p2.evaluate(()=>!!navigator.serviceWorker.controller),'msgLis',await p2.evaluate(()=>typeof window.CRadarOnReloadSoon));
await p2.evaluate(()=>navigator.serviceWorker.addEventListener('message',e=>{window.__m=e.data&&e.data.type;const s=document.getElementById('sw-stale-tip');if(s)s.style.display='block';}));
await p1.evaluate(()=>navigator.serviceWorker.ready.then(r=>r.active&&r.active.postMessage({type:'SKIP_WAITING'})));
await new Promise(r=>setTimeout(r,1500));
console.log('p2 msg',await p2.evaluate(()=>window.__m),'stale',await p2.evaluate(()=>{const s=document.getElementById('sw-stale-tip');return s&&getComputedStyle(s).display}));
console.log('errs',errs);await b.close();})()
