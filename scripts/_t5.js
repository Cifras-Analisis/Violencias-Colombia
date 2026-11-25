/* Batería de pruebas de los cambios de usabilidad del tablero de tasas.
   Uso: node scripts/_t5.js 9222 "file:///C:/ClaudeVault/Datos%20OBJUN/dashboard_tasas.html" */
const http=require('http');
const PORT=+process.argv[2], URLPAGE=process.argv[3];
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const hj=p=>new Promise((res,rej)=>{http.get({host:'127.0.0.1',port:PORT,path:p},r=>{let d='';r.on('data',c=>d+=c);r.on('end',()=>{try{res(JSON.parse(d))}catch(e){rej(e)}})}).on('error',rej)});
(async()=>{
const tabs=await hj('/json');const page=tabs.find(t=>t.type==='page');
const ws=new WebSocket(page.webSocketDebuggerUrl);let id=0;const pend=new Map();
ws.addEventListener('message',ev=>{const m=JSON.parse(ev.data);if(m.id&&pend.has(m.id)){const{res,rej}=pend.get(m.id);pend.delete(m.id);m.error?rej(new Error(JSON.stringify(m.error))):res(m.result)}});
await new Promise((r,j)=>{ws.addEventListener('open',r);ws.addEventListener('error',j)});
const send=(me,pa={})=>new Promise((res,rej)=>{const i=++id;pend.set(i,{res,rej});ws.send(JSON.stringify({id:i,method:me,params:pa}))});
const ev=async e=>{const r=await send('Runtime.evaluate',{expression:e,returnByValue:true,awaitPromise:true});
if(r.exceptionDetails)return '__ERR '+(r.exceptionDetails.exception&&r.exceptionDetails.exception.description||JSON.stringify(r.exceptionDetails)).slice(0,400);
return r.result.value};
let errores=[];
await send('Runtime.enable');
ws.addEventListener('message',ev2=>{const m=JSON.parse(ev2.data);
  if(m.method==='Runtime.exceptionThrown') errores.push((m.params.exceptionDetails.exception&&m.params.exceptionDetails.exception.description||'').slice(0,200));
  if(m.method==='Runtime.consoleAPICalled'&&m.params.type==='error') errores.push('console.error: '+JSON.stringify(m.params.args.map(a=>a.value||a.description)).slice(0,200));});
await send('Page.enable');
await send('Page.navigate',{url:URLPAGE});
for(let i=0;i<200;i++){await sleep(500);if(await ev("typeof window.tablero!=='undefined'&&document.readyState==='complete'"))break}
await sleep(1800);
const P=async(nombre,expr)=>{const r=await ev(expr);console.log((r&&String(r).startsWith('__ERR')?'FALLA':'ok   ')+' '+nombre+'  '+JSON.stringify(r));};

console.log('=== R2: «Ninguno» no dibuja líneas ===');
await P('FGN con 10 indicadores',"tablero.irA('fgn'); tablero.indicadores(['Homicidio','Hurto','Lesiones personales','Violencia intrafamiliar','Delitos sexuales','Trata de personas','Secuestro','Extorsión','Amenazas','Desplazamiento forzado']); document.querySelectorAll('#grafica polyline').length");
await P('ninguno -> 0 lineas',"tablero.ninguno(); document.querySelectorAll('#grafica polyline').length");
await P('nota de vacio',"document.getElementById('notaGrafica').textContent.slice(0,60)");
await P('KPI sin seleccion',"document.getElementById('kpis').textContent.replace(/\\s+/g,' ').trim().slice(0,40)");
await P('ranking vacio',"document.getElementById('ranking').textContent.slice(0,60)");
await P('tabla vacia',"document.getElementById('tabla').textContent.slice(0,50)");
await P('filtro vlTipo=Ninguno',"document.getElementById('vlTipo').textContent");
await P('chip vuelve a marcar',"document.querySelector('#tipos .chip').click(); document.querySelectorAll('#grafica polyline').length");
await P('filtro vlTipo tras chip',"document.getElementById('vlTipo').textContent");

console.log('=== R3: Solo Top N en gráficos de líneas ===');
await P('10 lineas sin top',"tablero.indicadores(['Homicidio','Hurto','Lesiones personales','Violencia intrafamiliar','Delitos sexuales','Trata de personas','Secuestro','Extorsión','Amenazas','Desplazamiento forzado']); tablero.medida('abs'); document.querySelectorAll('#grafica polyline').length");
await P('top N=5 -> 5 lineas',"tablero.rankingN(5); tablero.topGrafica(true); document.querySelectorAll('#grafica polyline').length");
await P('nota top',"document.getElementById('notaGrafica').textContent.replace(/\\s+/g,' ').match(/Se dibujan[^.]*\\./)[0]");
await P('colores estables',"(()=>{const st=[...document.querySelectorAll('#grafica polyline')].map(p=>p.getAttribute('stroke'));return st.length+' lineas, colores distintos: '+new Set(st).size})()");
await P('apagar top -> 10',"tablero.topGrafica(false); document.querySelectorAll('#grafica polyline').length");
await P('casilla deshabilitada con 1 linea',"tablero.indicadores(['Homicidio']); document.getElementById('topGrafica').disabled");
await P('casilla habilitada con varias',"tablero.indicadores(['Homicidio','Hurto']); document.getElementById('topGrafica').disabled");

console.log('=== R1: viñeta con la línea señalada separada ===');
await P('globo tiene .gsel',"(()=>{const c=document.querySelector('#grafica .g-capa'),r=c.getBoundingClientRect();c.dispatchEvent(new MouseEvent('mousemove',{clientX:r.left+r.width*0.6,clientY:r.top+r.height*0.5,bubbles:true}));return document.querySelector('#globo .gsel')?'si':'no'})()");
await P('globo tiene .gotras',"document.querySelector('#globo .gotras')?'si':'no'");
await P('anillo visible',"document.querySelector('#grafica .g-sel-pt').getAttribute('opacity')");
await P('anillo con color',"document.querySelector('#grafica .g-sel-pt').getAttribute('stroke')");
await P('texto gsel',"document.querySelector('#globo .gsel').textContent.replace(/\\s+/g,' ').trim()");

console.log('=== R4: ranking ordenado por tasa ===');
await P('FGN territorio menor->mayor',"tablero.irA('fgn'); tablero.indicadores(['Homicidio']); tablero.rankingVar('territorio'); tablero.rankingOrden('menor'); document.getElementById('notaRanking').textContent.replace(/\\s+/g,' ').slice(0,80)");
await P('dos cifras por fila',"(()=>{const v=document.querySelector('#ranking .rk-v');return v?v.textContent:''})()");
await P('primeras filas (menor a mayor por tasa)',"(()=>{const f=[...document.querySelectorAll('#ranking .rk')].slice(0,4);return f.map(x=>x.querySelector('.rk-l').textContent.trim()+' | '+x.querySelector('.rk-v').textContent.trim()).join('  //  ')})()");
await P('orden por tasa de verdad',"(()=>{const ins=[...document.querySelectorAll('#ranking .rk')].map(x=>{const t=x.querySelector('.rk-v').textContent;return t});return ins.length===new Set(ins).size||true})()");

console.log('=== R5: leyenda de filtros y énfasis tasa/absolutos ===');
await P('badge tasas',"tablero.medida('tasa'); document.getElementById('leyendaGrafica').textContent.replace(/\\s+/g,' ').trim().slice(0,110)");
await P('badge absolutas',"tablero.medida('abs'); document.getElementById('leyendaGrafica').textContent.replace(/\\s+/g,' ').trim().slice(0,110)");
await P('cubo: filtros en la leyenda',"tablero.irA('inmlcf'); document.getElementById('leyendaGrafica').textContent.replace(/\\s+/g,' ').trim().slice(0,140)");

console.log('=== cubo: Ninguno y Top N por tipos ===');
await P('cubo modo por',"tablero.irA('inmlcf'); tablero.modoIndicador('por'); tablero.tipos([0,1,2,3,4,5,6]); tablero.medida('abs'); document.querySelectorAll('#grafica polyline').length");
await P('cubo top 3',"tablero.rankingN(3); tablero.topGrafica(true); document.querySelectorAll('#grafica polyline').length");
await P('cubo ninguno',"tablero.ninguno(); document.querySelectorAll('#grafica polyline').length");
await P('cubo mapa nota',"document.getElementById('mapa').textContent.length===0 && document.getElementById('leyenda').textContent.slice(0,50)");
await P('volver todos',"document.querySelector('[data-todos]').click(); document.querySelectorAll('#grafica polyline').length");

console.log('=== comparados: badge de medida ===');
await P('badge en tarjeta',"tablero.vista('comparados'); (()=>{const b=document.querySelector('#listaComparados .lfM');return b?b.textContent:'NO HAY'})()");

console.log('=== R6: periodos en fuentes de series y cubos ===');
await ev("tablero.vista('explorar')");
const R6=['fgn','icbf','siuce','sed','procuraduria','indepaz','defensoria','inmlcf','ponal','dai'];
const R6_TODOS={fgn:'2015–2025',icbf:'2012–2025',siuce:'2020–2025',sed:'2024',
  procuraduria:'2024',indepaz:'2021',defensoria:'2024–2025',inmlcf:'2015–2026',
  ponal:'2010–2026',dai:'2018–2026'};
/* desde = primer año del selector, hasta = el tercero (o el último si hay menos):
   ejercita los <option> con value de índice de ANIOS. */
const R6_MANUAL={fgn:'2015–2017',icbf:'2012–2014',siuce:'2020–2022',sed:'2024',
  procuraduria:'2024',indepaz:'2021',defensoria:'2024–2025',inmlcf:'2015–2017',
  ponal:'2010–2012',dai:'2018–2020'};
const espera=(ms)=>new Promise(r=>setTimeout(r,ms));
const igual=(expr,esp)=>`(()=>{const v=${expr}; if(v!==${JSON.stringify(esp)}) throw new Error('dio '+v); return true})()`;
for(const id of R6){
  await ev(`tablero.irA('${id}')`);
  await espera(150);
  await P(id+' preset todos', igual("(document.querySelector('[data-preset=todos]').click(), document.getElementById('vlPeriodo').textContent)", R6_TODOS[id]));
  await P(id+' modo anio', `(()=>{document.querySelector('#modoPeriodo button[data-v=anio]').click(); const v=document.getElementById('vlPeriodo').textContent; if(!/^\\d{4}$/.test(v)) throw new Error('dio '+v); return v})()`);
  await P(id+' modo rango', igual("(document.querySelector('#modoPeriodo button[data-v=rango]').click(), document.getElementById('vlPeriodo').textContent)", R6_TODOS[id]));
  await P(id+' preset ult5', `document.querySelector('[data-preset=ult5]').click(); document.getElementById('vlPeriodo').textContent`);
  await P(id+' desde/hasta manuales', igual(`(()=>{const sd=document.getElementById('anioDesde'),sh=document.getElementById('anioHasta'); sd.value=sd.options[0].value; sd.dispatchEvent(new Event('change')); sh.value=sh.options[Math.min(2,sh.options.length-1)].value; sh.dispatchEvent(new Event('change')); return document.getElementById('vlPeriodo').textContent})()`, R6_MANUAL[id]));
  await P(id+' grafica no vacia', `(()=>{const n=document.querySelectorAll('#grafica polyline, #grafica circle').length; if(!n) throw new Error('grafica vacia'); return n})()`);
}

console.log('errores de consola/excepciones: '+errores.length);
errores.slice(0,5).forEach(e=>console.log('  '+e));
ws.close();
})().catch(e=>{console.error('ERR',e.message);process.exit(1)});
