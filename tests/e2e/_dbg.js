const p=require('puppeteer-core');
(async()=>{const b=await p.launch({executablePath:'/usr/bin/google-chrome',headless:'new',args:['--no-sandbox']});
const pg=await b.newPage();pg.on('console',m=>console.log('C',m.type(),m.text().slice(0,200)));pg.on('pageerror',e=>console.log('PE',String(e).slice(0,200)));
pg.on('serviceworker',sw=>console.log('SW event'));
await pg.goto('http://localhost:8099/index.html',{waitUntil:'networkidle0'});await new Promise(r=>setTimeout(r,1500));
console.log(await pg.evaluate(async()=>{try{const r=await navigator.serviceWorker.register('sw/sw.js');return 'reg '+r.scope+' ctrl='+!!navigator.serviceWorker.controller+(await navigator.serviceWorker.getRegistration()?' hasGet':' noGet');}catch(e){return 'ERR '+e.message}}));
await new Promise(r=>setTimeout(r,1500));
console.log(await pg.evaluate(async()=>{const r=await navigator.serviceWorker.getRegistration();return r?'reg ok waiting='+!!r.waiting+' inst='+!!r.installing+' ctrl='+!!navigator.serviceWorker.controller:'no reg'}));
await b.close()})()
