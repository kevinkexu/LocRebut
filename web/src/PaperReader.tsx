import { useEffect, useMemo, useRef, useState } from 'react'
import { useI } from './i18n'
import { Icon, Sk } from './ui'

type Block = { i: number; kind: string; page: number; section: string; anchors: [string, string][]; text: string }
export type Goto = { kind: string; label: string; idx?: number; again?: boolean }
export const gotoPaper = (g: Goto) => window.dispatchEvent(new CustomEvent('rd-goto', { detail: g }))

const NAME: Record<string, string> = { section: 'Section', table: 'Table', figure: 'Figure', equation: 'Eq.', theorem: 'Theorem', algorithm: 'Algorithm' }
const TAG: Record<string, string> = { table: 'Table', figure: 'Figure', equation: 'Eq.', algorithm: 'Algorithm' }

// MinerU tables arrive as a caption line and then rows joined by " | "
function parseTable(text: string) {
  const cap: string[] = [], rows: string[][] = []
  text.split('\n').forEach(l => { if (l.includes(' | ')) rows.push(l.split(' | ').map(c => c.trim())); else if (!rows.length) cap.push(l) })
  return { cap: cap.join(' ').trim(), rows }
}
const dec = (x: string) => x.replace(/&amp;/g, '&').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&#39;/g, "'")
const anchorOf = (b: Block) => b.anchors.find(a => a[0] === b.kind) || b.anchors[0]
const headLabel = (b: Block) => { const a = b.anchors.find(x => x[0] === 'section'); return a ? a[1] : '' }

export function PaperReader({ ms, busy, onPick, onClose, drawer }: { ms: { manuscript_id: string; title?: string; name?: string; parser?: string } | null; busy: boolean; onPick: () => void; onClose?: () => void; drawer?: boolean }) {
  const { t } = useI()
  const [blocks, setBlocks] = useState<Block[] | null>(null)
  const [filter, setFilter] = useState<'all' | 'table' | 'figure'>('all')
  const [focus, setFocus] = useState<{ i: number; label: string; ok: boolean } | null>(null)
  const box = useRef<HTMLDivElement>(null)
  const pend = useRef<Goto | null>(null)
  const id = ms?.manuscript_id || ''

  useEffect(() => {
    setBlocks(null); setFocus(null); setFilter('all')
    if (!id) return
    let dead = false
    fetch('/api/ms_blocks/' + encodeURIComponent(id)).then(r => r.json()).then(j => { if (!dead) setBlocks(j.blocks || []) }).catch(() => { if (!dead) setBlocks([]) })
    return () => { dead = true }
  }, [id])

  const find = (g: Goto): number => {
    if (!blocks) return -1
    if (g.idx != null && blocks[g.idx]) return g.idx
    let b = blocks.find(x => x.anchors.some(a => a[0] === g.kind && a[1] === g.label))
    if (!b && g.kind === 'section') b = blocks.find(x => x.anchors.some(a => a[0] === 'section' && a[1].startsWith(g.label + '.')))
    return b ? b.i : -1
  }
  const go = (g: Goto) => {
    const label = g.idx != null && !g.label ? '' : `${NAME[g.kind] || g.kind} ${g.label}`
    const i = find(g)
    if (i < 0) { setFocus({ i: -1, label, ok: false }); return }
    if (filter !== 'all' && blocks![i].kind !== filter) setFilter('all')
    setFocus({ i, label, ok: true })
    setTimeout(() => { const el = document.getElementById('pb-' + i); const c = box.current; if (el && c) c.scrollTo({ top: el.offsetTop - 14, behavior: 'smooth' }) }, 60)
  }
  useEffect(() => {
    const f = (e: Event) => { const g = (e as CustomEvent).detail as Goto; if (!blocks) { pend.current = g; return } go(g) }
    window.addEventListener('rd-goto', f); return () => window.removeEventListener('rd-goto', f)
  })
  useEffect(() => { if (blocks && pend.current) { const g = pend.current; pend.current = null; go(g) } }, [blocks])

  const jump = useMemo(() => (blocks || []).filter(b => b.kind === 'heading' || b.kind === 'table' || b.kind === 'figure').map(b => {
    const a = anchorOf(b); return { i: b.i, text: b.kind === 'heading' ? `${a ? a[1] + '  ' : ''}${b.text.replace(/^[\d.]+\s*/, '').slice(0, 44)}` : `${TAG[b.kind]} ${a ? a[1] : ''}` }
  }), [blocks])
  const shown = (blocks || []).filter(b => filter === 'all' ? true : b.kind === filter)
  const title = ms?.title || ms?.name || ''
  const nT = (blocks || []).filter(b => b.kind === 'table').length, nF = (blocks || []).filter(b => b.kind === 'figure').length

  return (
    <div className={'reader' + (drawer ? ' reader-drawer' : '')}>
      <div className="reader-head">
        <div className="flex items-center gap-2">
          <Icon n="book" s={16} className="shrink-0 text-ink3" />
          <span className="min-w-0 flex-1 truncate text-[0.875rem] font-semibold" title={title}>{ms ? title || t('readerTitle') : t('readerTitle')}</span>
          {onClose && <button className="hv grid size-8 place-items-center" aria-label={t('readerHide')} onClick={onClose}><Icon n="close" s={15} /></button>}
        </div>
        {ms && blocks && blocks.length > 0 && <div className="mt-2 flex flex-wrap items-center gap-1.5">
          {(['all', 'table', 'figure'] as const).map(k => <button key={k} className={`chip !px-2.5 !py-1 !text-[0.75rem] ${filter === k ? 'on' : ''}`} onClick={() => setFilter(k)}>{k === 'all' ? t('readerAll') : k === 'table' ? t('readerTables', { n: nT }) : t('readerFigures', { n: nF })}</button>)}
          <select className="reader-jump" value="" aria-label={t('readerJump')} onChange={e => { const i = +e.target.value; if (!isNaN(i)) { setFilter('all'); setFocus({ i, label: '', ok: true }); setTimeout(() => { const el = document.getElementById('pb-' + i); const c = box.current; if (el && c) c.scrollTo({ top: el.offsetTop - 14, behavior: 'smooth' }) }, 60) } }}>
            <option value="">{t('readerJump')}</option>
            {jump.map(j => <option key={j.i} value={j.i}>{j.text}</option>)}
          </select>
        </div>}
      </div>
      {focus && <div className={'reader-note ' + (focus.ok ? 'ok' : 'no')}>
        <span className="min-w-0 flex-1">{focus.ok ? (focus.label ? t('readerCited', { x: focus.label }) : t('readerHere')) : t('readerNotFound', { x: focus.label })}</span>
        <button className="hv grid size-6 place-items-center" aria-label={t('readerHide')} onClick={() => setFocus(null)}><Icon n="close" s={12} /></button>
      </div>}
      <div ref={box} className="reader-body scroll">
        {!ms && !busy && <div className="reader-empty">
          <Icon n="book" s={30} className="text-ink3" />
          <p className="m-0 text-[0.9375rem] font-semibold">{t('readerEmptyH')}</p>
          <p className="m-0 max-w-[22rem] text-[0.8125rem] leading-relaxed text-ink3">{t('readerEmptyP')}</p>
          <button className="chip" onClick={onPick}><Icon n="plus" s={15} />{t('paperPdf')}</button>
        </div>}
        {ms && !blocks && <div className="p-1"><Sk n={8} /></div>}
        {busy && !ms && <div className="p-1"><Sk n={8} /></div>}
        {ms && blocks && blocks.length === 0 && <p className="m-0 p-2 text-[0.8125rem] text-ink3">{t('readerNone')}</p>}
        {shown.map(b => {
          const on = focus?.ok && focus.i === b.i
          const a = anchorOf(b)
          const cls = 'pb ' + (on ? 'pb-on ' : '')
          if (b.kind === 'heading') return <h3 key={b.i} id={'pb-' + b.i} className={cls + 'pb-h'}>{headLabel(b) && <span className="pb-tag">§ {headLabel(b)}</span>}{b.text.replace(/^[A-Z]?[\d.]+\s+/, '')}</h3>
          if (b.kind === 'table') { const { cap, rows } = parseTable(b.text); return <div key={b.i} id={'pb-' + b.i} className={cls + 'pb-card'}>
            <div className="pb-cap"><span className="pb-tag">{TAG.table} {a ? a[1] : ''}</span><span className="min-w-0 flex-1">{dec(cap)}</span><span className="pb-pg">p. {b.page}</span></div>
            {rows.length > 0 && <div className="pb-tbl scroll"><table><tbody>{rows.slice(0, 40).map((r, ri) => <tr key={ri}>{r.map((c, ci) => ri === 0 ? <th key={ci}>{dec(c)}</th> : <td key={ci}>{dec(c)}</td>)}</tr>)}</tbody></table></div>}
          </div> }
          if (b.kind === 'figure') return <div key={b.i} id={'pb-' + b.i} className={cls + 'pb-card'}>
            <div className="pb-cap"><span className="pb-tag">{TAG.figure} {a ? a[1] : ''}</span><span className="min-w-0 flex-1">{b.text}</span><span className="pb-pg">p. {b.page}</span></div></div>
          if (b.kind === 'equation' || b.kind === 'algorithm') return <pre key={b.i} id={'pb-' + b.i} className={cls + 'pb-code scroll'}>{b.text}</pre>
          return <p key={b.i} id={'pb-' + b.i} className={cls + 'pb-p'}>{dec(b.text).replace(/\*\*/g, '')}</p>
        })}
      </div>
    </div>
  )
}
