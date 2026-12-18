import { useCallback, useEffect, useRef, useState, type RefObject } from 'react'
import * as pdfjs from 'pdfjs-dist'
import workerUrl from 'pdfjs-dist/build/pdf.worker.min.mjs?url'
import 'pdfjs-dist/web/pdf_viewer.css'
import { useI } from './i18n'
import { Icon, Sk } from './ui'
import { PaperReader, type Goto } from './PaperReader'

pdfjs.GlobalWorkerOptions.workerSrc = workerUrl

type Block = { i: number; kind: string; page: number; section: string; anchors: [string, string][]; text: string }
type Rect = { l: number; t: number; w: number; h: number }          // in PDF points at scale 1, origin top left
type Hl = { page: number; rects: Rect[] }
const NAME: Record<string, string> = { section: 'Section', table: 'Table', figure: 'Figure', equation: 'Eq.', theorem: 'Theorem', algorithm: 'Algorithm' }
const dec = (x: string) => x.replace(/&amp;/g, '&').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&#39;/g, "'")
const alnum = (s: string) => s.toLowerCase().replace(/[^a-z0-9]/g, '')

// where a block of the parsed paper sits on its page of the original PDF: match its first words against the page's own text
async function locate(doc: any, page: number, text: string, span: number): Promise<Rect[]> {
  const need = alnum(dec(text).replace(/\*\*/g, '')).slice(0, 48)
  if (need.length < 6) return []
  const p = await doc.getPage(page), vp = p.getViewport({ scale: 1 }), tc = await p.getTextContent()
  const items: any[] = tc.items.filter((x: any) => typeof x.str === 'string' && x.str.length)
  let norm = ''; const own: number[] = []
  items.forEach((it, k) => { for (const ch of it.str.toLowerCase()) if (/[a-z0-9]/.test(ch)) { norm += ch; own.push(k) } })
  const at = norm.indexOf(need)
  if (at < 0) return []
  const first = own[at], last = own[Math.min(own.length - 1, at + Math.max(1, span) - 1)]
  const out: Rect[] = []
  for (let k = first; k <= last; k++) {
    const it = items[k]; if (!it.str.trim()) continue
    const m = pdfjs.Util.transform(vp.transform, it.transform)
    const h = Math.hypot(m[2], m[3]) || it.height, w = it.width * vp.scale
    const r: Rect = { l: m[4], t: m[5] - h * 0.92, w, h: h * 1.18 }
    const prev = out[out.length - 1]
    if (prev && Math.abs(prev.t - r.t) < h * 0.6 && r.l >= prev.l - 2) { const right = Math.max(prev.l + prev.w, r.l + r.w); prev.w = right - prev.l; prev.h = Math.max(prev.h, r.h) }
    else out.push(r)
  }
  return out
}

function Page({ doc, n, w, h, scale, hl, root }: { doc: any; n: number; w: number; h: number; scale: number; hl?: Hl; root: RefObject<HTMLDivElement | null> }) {
  const wrap = useRef<HTMLDivElement>(null), cv = useRef<HTMLCanvasElement>(null), tx = useRef<HTMLDivElement>(null)
  const [near, setNear] = useState(n <= 2)
  useEffect(() => {
    const el = wrap.current; if (!el) return
    const io = new IntersectionObserver(es => setNear(es[0].isIntersecting), { root: root.current, rootMargin: '1400px 0px' })
    io.observe(el); return () => io.disconnect()
  }, [root])
  useEffect(() => {
    const c = cv.current, t = tx.current; if (!c || !t) return
    if (!near) { c.width = 0; c.height = 0; t.replaceChildren(); return }
    let dead = false, task: any = null, tl: any = null
    ;(async () => {
      const p = await doc.getPage(n); if (dead) return
      const vp = p.getViewport({ scale }), dpr = Math.min(window.devicePixelRatio || 1, 2.5)
      c.width = Math.floor(vp.width * dpr); c.height = Math.floor(vp.height * dpr)
      task = p.render({ canvasContext: c.getContext('2d')!, viewport: vp, transform: dpr !== 1 ? [dpr, 0, 0, dpr, 0, 0] : undefined })
      try { await task.promise } catch { return }
      if (dead) return
      t.replaceChildren(); t.style.setProperty('--scale-factor', String(scale)); t.style.setProperty('--total-scale-factor', String(scale))
      try { tl = new pdfjs.TextLayer({ textContentSource: p.streamTextContent(), container: t, viewport: vp }); await tl.render() } catch { /* the page is still readable without a text layer */ }
    })()
    return () => { dead = true; try { task?.cancel() } catch { /* done */ } try { tl?.cancel() } catch { /* done */ } }
  }, [doc, n, scale, near])
  return (
    <div ref={wrap} className="pdf-page" data-p={n} style={{ width: w, height: h }}>
      <canvas ref={cv} style={{ width: w, height: h }} />
      <div ref={tx} className="textLayer" />
      {hl && hl.page === n && hl.rects.map((r, i) => <div key={i} className="pdf-hl" style={{ left: (r.l - 3) * scale, top: (r.t - 2) * scale, width: (r.w + 6) * scale, height: (r.h + 4) * scale }} />)}
    </div>
  )
}

export function PdfReader({ ms, src, busy, onPick, onClose, drawer }: { ms: { manuscript_id: string; title?: string; name?: string; parser?: string } | null; src: string | null; busy: boolean; onPick: () => void; onClose?: () => void; drawer?: boolean }) {
  const { t } = useI()
  const [doc, setDoc] = useState<any>(null)
  const [fail, setFail] = useState(false)
  const [dims, setDims] = useState<{ w: number; h: number }[]>([])
  const [blocks, setBlocks] = useState<Block[] | null>(null)
  const [width, setWidth] = useState(0)
  const [zoom, setZoom] = useState(1)
  const [cur, setCur] = useState(1)
  const [hl, setHl] = useState<Hl | undefined>()
  const [focus, setFocus] = useState<{ label: string; ok: boolean; page?: number } | null>(null)
  const box = useRef<HTMLDivElement>(null)
  const pend = useRef<Goto | null>(null)
  const id = ms?.manuscript_id || ''

  useEffect(() => {
    setDoc(null); setFail(false); setDims([]); setHl(undefined); setFocus(null); setCur(1)
    if (!src) return
    let dead = false
    const task = pdfjs.getDocument({ url: src })
    task.promise.then(async d => {
      if (dead) return
      const ds: { w: number; h: number }[] = []
      for (let i = 1; i <= d.numPages; i++) { const p = await d.getPage(i), v = p.getViewport({ scale: 1 }); ds.push({ w: v.width, h: v.height }) }
      if (!dead) { setDims(ds); setDoc(d) }
    }).catch(() => { if (!dead) setFail(true) })
    return () => { dead = true; try { task.destroy() } catch { /* done */ } }
  }, [src])
  useEffect(() => {
    setBlocks(null)
    if (!id) return
    let dead = false
    fetch('/api/ms_blocks/' + encodeURIComponent(id)).then(r => r.json()).then(j => { if (!dead) setBlocks(j.blocks || []) }).catch(() => { if (!dead) setBlocks([]) })
    return () => { dead = true }
  }, [id])
  useEffect(() => {
    const el = box.current; if (!el) return
    const ro = new ResizeObserver(() => setWidth(el.clientWidth)); ro.observe(el); setWidth(el.clientWidth); return () => ro.disconnect()
  }, [doc, fail])

  const fit = dims.length && width ? (width - 28) / Math.max(...dims.map(d => d.w)) : 1
  const scale = fit * zoom
  const sizes = dims.map(d => ({ w: Math.floor(d.w * scale), h: Math.floor(d.h * scale) }))
  const offsetOf = (n: number) => { let y = 14; for (let i = 0; i < n - 1; i++) y += (sizes[i]?.h || 0) + 12; return y }
  const toPage = (n: number, dy = 0) => { const c = box.current; if (c) c.scrollTo({ top: Math.max(0, offsetOf(n) + dy - 16), behavior: 'smooth' }) }

  const find = (g: Goto): Block | undefined => {
    if (!blocks) return
    if (g.idx != null && blocks[g.idx]) return blocks[g.idx]
    let b = blocks.find(x => x.anchors.some(a => a[0] === g.kind && a[1] === g.label))
    if (!b && g.kind === 'section') b = blocks.find(x => x.anchors.some(a => a[0] === 'section' && a[1].startsWith(g.label + '.')))
    return b
  }
  const go = useCallback(async (g: Goto) => {
    const label = g.idx != null && !g.label ? '' : `${NAME[g.kind] || g.kind} ${g.label}`
    const b = find(g)
    if (!b || !doc) { setHl(undefined); setFocus({ label, ok: false }); return }
    const cap = b.kind === 'table' || b.kind === 'figure'
    const text = b.text.split('\n')[0]
    let page = Math.min(Math.max(1, b.page || 1), doc.numPages), rects: Rect[] = []
    for (const q of [page, page + 1, page - 1]) { if (q < 1 || q > doc.numPages) continue; rects = await locate(doc, q, text, Math.min(alnum(dec(text)).length, cap ? 500 : 420)); if (rects.length) { page = q; break } }
    setHl(rects.length ? { page, rects } : undefined); setFocus({ label, ok: true, page })
    setTimeout(() => toPage(page, rects.length ? rects[0].t * scale - 70 : 0), 80)
  }, [blocks, doc, scale, sizes.length])
  const goRef = useRef(go); goRef.current = go
  useEffect(() => {
    const f = (e: Event) => { const g = (e as CustomEvent).detail as Goto; if (!blocks || !doc) { pend.current = g; return } goRef.current(g) }
    window.addEventListener('rd-goto', f); return () => window.removeEventListener('rd-goto', f)
  }, [blocks, doc])
  useEffect(() => { if (blocks && doc && pend.current) { const g = pend.current; pend.current = null; setTimeout(() => goRef.current(g), 120) } }, [blocks, doc, width])

  const onScroll = () => {
    const c = box.current; if (!c || !sizes.length) return
    const y = c.scrollTop + c.clientHeight * 0.35; let acc = 14, p = 1
    for (let i = 0; i < sizes.length; i++) { if (y >= acc) p = i + 1; acc += sizes[i].h + 12 }
    setCur(p)
  }
  const jumpTo = (n: number) => { if (n >= 1 && n <= dims.length) { setCur(n); toPage(n) } }

  if (fail || (ms && !src)) return <PaperReader ms={ms} busy={busy} onPick={onPick} onClose={onClose} drawer={drawer} />
  const title = ms?.title || ms?.name || ''
  return (
    <div className={'reader' + (drawer ? ' reader-drawer' : '')}>
      <div className="reader-head">
        <div className="flex items-center gap-2">
          <Icon n="book" s={16} className="shrink-0 text-ink3" />
          <span className="min-w-0 flex-1 truncate text-[0.875rem] font-semibold" title={title}>{ms ? title || t('readerTitle') : t('readerTitle')}</span>
          {onClose && <button className="hv grid size-8 place-items-center" aria-label={t('readerHide')} onClick={onClose}><Icon n="close" s={15} /></button>}
        </div>
        {doc && <div className="pdf-bar">
          <button className="chip !px-2 !py-1" aria-label="Previous page" disabled={cur <= 1} onClick={() => jumpTo(cur - 1)}>‹</button>
          <input className="pdf-pg" value={cur} aria-label="Page" onChange={e => { const n = +e.target.value; if (!isNaN(n)) jumpTo(n) }} /><span className="text-[0.75rem] text-ink3">/ {dims.length}</span>
          <button className="chip !px-2 !py-1" aria-label="Next page" disabled={cur >= dims.length} onClick={() => jumpTo(cur + 1)}>›</button>
          <span className="flex-1" />
          <button className="chip !px-2.5 !py-1" aria-label="Zoom out" disabled={zoom <= 0.6} onClick={() => setZoom(z => Math.max(0.6, +(z - 0.2).toFixed(2)))}>−</button>
          <button className="chip !px-2 !py-1 !text-[0.75rem]" aria-label="Fit width" onClick={() => setZoom(1)}>{Math.round(zoom * 100)}%</button>
          <button className="chip !px-2.5 !py-1" aria-label="Zoom in" disabled={zoom >= 2.6} onClick={() => setZoom(z => Math.min(2.6, +(z + 0.2).toFixed(2)))}>+</button>
        </div>}
      </div>
      {focus && <div className={'reader-note ' + (focus.ok ? 'ok' : 'no')}>
        <span className="min-w-0 flex-1">{focus.ok ? (focus.label ? t('readerCited', { x: focus.label }) : t('readerHere')) : t('readerNotFound', { x: focus.label })}{focus.ok && focus.page ? ` · p. ${focus.page}` : ''}</span>
        <button className="hv grid size-6 place-items-center" aria-label={t('readerHide')} onClick={() => { setFocus(null); setHl(undefined) }}><Icon n="close" s={12} /></button>
      </div>}
      <div ref={box} className="pdf-body scroll" onScroll={onScroll}>
        {!ms && !busy && <div className="reader-empty">
          <Icon n="book" s={30} className="text-ink3" />
          <p className="m-0 text-[0.9375rem] font-semibold">{t('readerEmptyH')}</p>
          <p className="m-0 max-w-[22rem] text-[0.8125rem] leading-relaxed text-ink3">{t('readerEmptyP')}</p>
          <button className="chip" onClick={onPick}><Icon n="plus" s={15} />{t('paperPdf')}</button>
        </div>}
        {busy && !ms && <div className="p-1"><Sk n={8} /></div>}
        {ms && !doc && <div className="p-1"><Sk n={8} /></div>}
        {doc && sizes.map((s, i) => <Page key={i} doc={doc} n={i + 1} w={s.w} h={s.h} scale={scale} hl={hl} root={box} />)}
      </div>
    </div>
  )
}
