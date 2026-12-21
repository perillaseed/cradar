const pup=require('puppeteer-core');
(async()=>{const b=await pup.launch({executablePath:'/usr/bin/google-chrome',args:['--no-sandbox'],headless:'new'});
const c=await b.createBrowserContext();const errs=[];
const p1=await c.newPage(),p2=await c.newPage();
for(const p of [p1,p2]){p.on('pageerror',e=>errs.push('pageerror '+e.message));p.on('console',m=>{if(m.type()==='error')errs.push('CONSOLE '+m.text())})}
await p1.goto('http://localhost:8099/index.html',{waitUntil:'load'});await new Promise(r=>setTimeout(r,1200));
await p2.goto('http://localhost:8099/index.html',{waitUntil:'load'});await new Promise(r=>setTimeout(r,1200));
await p2.evaluate(()=>{window.__m=[];navigator.serviceWorker.addEventListener('message',e=>window.__m.push(e.data&&e.data.type))});
await p1.evaluate(()=>document.getElementById('sw-now').click());
await new Promise(r=>setTimeout(r,2500));
console.log('p2msgs',await p2.evaluate(()=>window.__m),'stale',await p2.evaluate(()=>{const s=document.getElementById('sw-stale-tip');return s&&getComputedStyle(s).display+'|'+s.textContent.slice(0,40)}));
console.log('errs',errs);await b.close();})()
