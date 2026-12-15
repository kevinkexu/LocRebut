// Lists, per locale, UI keys missing or identical to English; exits 1 if any. Run: node web/scripts/i18n_audit.cjs
const fs = require('fs'); const f = process.argv[2] || require('path').join(__dirname, '../src/i18n.tsx')
const s = fs.readFileSync(f, 'utf8')
const blk = n => { const i = s.indexOf('const ' + n + ': Dict = {'); const j = s.indexOf('\n}', i); return s.slice(i + ('const ' + n + ': Dict = {').length, j) }
const parse = b => { const o = {}; const re = /(?:^|[ ,{\n])([A-Za-z_:][\w:]*)\s*:\s*(['"`])((?:\\.|(?!\2).)*)\2/gm; let m; while ((m = re.exec(b))) o[m[1]] = m[3]; return o }
const en = parse(blk('en')); const ALLOW = new Set((process.env.ALLOW || 'openreview').split(',').filter(Boolean))
const same = v => /^[\s\d{}\w%·.:/+-]*$/.test(v) && !/[a-z]{3}/i.test(v.replace(/\{\w+\}/g, ''))
let bad = 0; const out = {}
for (const L of ['zh', 'ja']) {
  const d = parse(blk(L)); const miss = [], ident = []
  for (const k of Object.keys(en)) { if (!(k in d)) miss.push(k); else if (d[k] === en[k] && !same(en[k]) && !ALLOW.has(k)) ident.push(k) }
  out[L] = { miss, ident }; bad += miss.length + ident.length
}
if (process.argv[3] === 'dump') { const L = process.argv[4]; const o = {}; for (const k of [...out[L].miss, ...out[L].ident]) o[k] = en[k]; console.log(JSON.stringify(o, null, 1)) }
else console.log(JSON.stringify(Object.fromEntries(Object.entries(out).map(([L, v]) => [L, { missing: v.miss.length, identical: v.ident, }]))))
process.exit(bad ? 1 : 0)
