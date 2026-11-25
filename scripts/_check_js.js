const fs = require('fs');
const html = fs.readFileSync(process.argv[2], 'utf8');
const m = html.match(/<script>([\s\S]*?)<\/script>/g);
if (!m) { console.log('no <script>'); process.exit(1); }
let code = m.map(s => s.replace(/^<script>/, '').replace(/<\/script>$/, '')).join('\n');
code = code.replace('__ARRANQUE__', ';\n');
try { new Function(code); console.log('SYNTAX OK (' + code.length + ' chars)'); }
catch (e) { console.log('SYNTAX ERROR:', e.message); process.exit(1); }

/* ------------------------------------------------------------------ */
/* D1: identidad de los cubos incrustados (HTML ya generado)           */
/*   a) datos: T == H + M + NO en todo terr/ind/grupo/año (los bloques  */
/*      «solo totales» como siuce/indepaz/defensoria se saltan)        */
/*   b) den: T == H + M                                                */
/*   c) todas == Σ grupos disjuntos (+ Sin Información como propio)    */
/*   d) los literales internos NO_/nSI nunca quedan como etiqueta       */
/*      visible: se revisan los rótulos que viajan al tablero          */
/*   e) Σ del cruce FGN revalidada por la identidad disjunta de fgn     */
/*   f) def_anios dentro de 2015-2025 para todas las fuentes           */
/* ------------------------------------------------------------------ */
const d0 = html.indexOf('const D=');
if (d0 < 0) { console.log('sin cubo D (plantilla cruda): solo sintaxis'); process.exit(0); }
const fin = html.indexOf('\n/*', d0);
let js = html.slice(d0 + 'const D='.length, fin).trim();
if (js.endsWith(';')) js = js.slice(0, -1);
const D = JSON.parse(js);
let celdas = 0; const mal = [];
const vNV = x => (x == null || !isFinite(x)) ? 0 : x;
const DISJ = {
  inmlcf: ['men', 'jug', 'adu', 'se'],
  ponal: ['men', 'jug', 'adu', 'se'],
  capturas: ['m14', 'jug', 'adu', 'se'],
  fgn: ['jug', 'young', 'adu27', 'adu60', 'se'],   /* jug26/adu27p: redundantes */
  icbf: ['n05', 'n611', 'n1217', 'n18p', 'nSI'],
};
for (const [id, f] of Object.entries(D.fuentes || {})) {
  for (const [t, perd] of Object.entries(f.datos || {})) {
    for (const [iStr, bloques] of Object.entries(perd)) {
      /* (a) T == H + M + NO */
      for (const [g, b] of Object.entries(bloques)) {
        const anios = new Set([].concat(
          Object.keys(b.T || {}), Object.keys(b.H || {}),
          Object.keys(b.M || {}), Object.keys(b.NO || {})));
        const soloT = !((b.H && Object.keys(b.H).length) ||
                        (b.M && Object.keys(b.M).length) ||
                        (b.NO && Object.keys(b.NO).length));
        if (soloT) continue;
        for (const a of anios) {
          const tt = b.T && b.T[a];
          if (tt == null) continue;
          celdas++;
          const h = vNV(b.H && b.H[a]), mm = vNV(b.M && b.M[a]),
                no = vNV(b.NO && b.NO[a]);
          if (h + mm + no !== tt)
            mal.push(id + ' ' + t + '/' + iStr + '/' + g + '/' + a +
                     ': T=' + tt + ' != ' + h + '+' + mm + '+' + no);
        }
      }
      /* (b) den: T == H + M */
      const den = (f.den || {})[t];
      if (den) for (const [iStr2, perDen] of Object.entries(den)) {
        for (const [g, dgb] of Object.entries(perDen)) {
          const anios = new Set([].concat(
            Object.keys(dgb.T || {}), Object.keys(dgb.H || {}),
            Object.keys(dgb.M || {})));
          for (const a of anios) {
            const tt = dgb.T && dgb.T[a];
            if (tt == null) continue;
            celdas++;
            if (vNV(dgb.H && dgb.H[a]) + vNV(dgb.M && dgb.M[a]) !== tt)
              mal.push(id + ' den ' + t + '/' + iStr2 + '/' + g + '/' + a +
                       ': T=' + tt + ' != H+M');
          }
        }
      }
      /* (c)/(e) todas == Σ disjuntas (ausentes cuentan cero) */
      const disj = DISJ[id];
      if (disj && bloques.todas) {
        for (const a in (bloques.todas.T || {})) {
          const tt = bloques.todas.T[a];
          if (tt == null) continue;
          const s = disj.reduce((x, g) =>
            x + vNV((bloques[g] || {}).T && ((bloques[g].T || {})[a])), 0);
          celdas++;
          if (s !== tt)
            mal.push(id + ' ' + t + '/' + iStr + '/todas[' + a + ']=' + tt +
                     ' != SUMA(' + disj.join('+') + ')=' + s);
        }
      }
      /* (d) sin literales internos en los rótulos Publicos */
      for (const lab of (f.grupos || []).map(g => g[1])) {
        if (/\b(NO_|nSI)\b/.test(lab))
          mal.push(id + ' rótulo interno visible en grupos: ' + lab);
      }
    }
  }
  /* (f) def_anios dentro de 2015-2025 */
  const da = f.def_anios;
  if (!da || da.length !== 2 || isNaN(da[0]) || isNaN(da[1]) ||
      da[0] < 2015 || da[1] > 2025 || da[0] > da[1])
    mal.push(id + ' def_anios fuera de 2015-2025: ' + JSON.stringify(da));
}
if (mal.length) {
  console.log('CUBOS MAL (' + mal.length + ' de ' + celdas + ' celdas):');
  mal.slice(0, 15).forEach(x => console.log('  ·', x));
  process.exit(2);
}
console.log('CUBOS OK — ' + celdas + ' identidades: T=H+M+NO, den T=H+M, todas=SUMA(+SI), def_anios');
