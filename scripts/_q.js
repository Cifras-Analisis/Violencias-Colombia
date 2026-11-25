const http=require('http');const PORT=+process.argv[2];const URLPAGE=process.argv[3];const EXPR=process.argv[4];
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const hj=p=>new Promise((res,rej)=>{http.get({host:'127.0.0.1',port:PORT,path:p},r=>{let d='';r.on('data',c=>d+=c);r.on('end',()=>{try{res(JSON.parse(d))}catch(e){rej(e)}})}).on('error',rej)});
(async()=>{const tabs=await hj('/json');const page=tabs.find(t=>t.type==='page');
const ws=new WebSocket(page.webSocketDebuggerUrl);let id=0;const pend=new Map();
ws.addEventListener('message',ev=>{const m=JSON.parse(ev.data);if(m.id&&pend.has(m.id)){const{res,rej}=pend.get(m.id);pend.delete(m.id);m.error?rej(new Error(JSON.stringify(m.error))):res(m.result)}});
await new Promise((r,j)=>{ws.addEventListener('open',r);ws.addEventListener('error',j)});
const send=(me,pa={})=>new Promise((res,rej)=>{const i=++id;pend.set(i,{res,rej});ws.send(JSON.stringify({id:i,method:me,params:pa}))});
const ev=async e=>{const r=await send('Runtime.evaluate',{expression:e,returnByValue:true,awaitPromise:true});
if(r.exceptionDetails)return '__ERR '+JSON.stringify(r.exceptionDetails.exception&&r.exceptionDetails.exception.description||r.exceptionDetails).slice(0,400);
return r.result.value};
await send('Page.enable');await send('Runtime.enable');await send('Page.navigate',{url:URLPAGE});
for(let i=0;i<200;i++){await sleep(500);if(await ev("typeof window.tablero!=='undefined'&&document.readyState==='complete'"))break}
await sleep(1500);
const out=await ev(EXPR);console.log(typeof out==='string'?out:JSON.stringify(out,null,1));ws.close();
})().catch(e=>{console.error('ERR',e.message);process.exit(1)});
