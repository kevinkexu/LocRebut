import type React from 'react'
import { ModeIcon } from './ModePicker'
import { useEffect, useMemo, useRef, useState } from 'react'
import { useI, NOW, tr, locVerdict, ptrLoc } from './i18n'
import { Icon, Sk, nice, shorten, venueY } from './ui'
import { gotoPaper } from './PaperReader'

export type Turn = {
  id: string; review: string; draft: string; hasDraft: boolean; label: string; followUp: boolean
  concerns: any[]; spans: number[][]; precs: any[][]; panel: any; ac: any; rubric: any; evidence: any[][]; checks: any[] | null; flips: any[]; coverage: any; state: any; msTitle: string
  step: number; lat: number; total: number; done: boolean; err: string
  round: number; reused: boolean; pointers: any[]; parser: string; source: string; vs?: number; mode?: string; modeLabel?: string; kind?: string   // kind: 'panel' (reviewers and an area chair) or 'single' (one verdict); source: 'demo' (written for the demo), 'authors' (the real reply), '' (the user's own)
}
export const newTurn = (p: Partial<Turn>): Turn => ({ id: '', review: '', draft: '', hasDraft: false, label: '', followUp: false, concerns: [], spans: [], precs: [], panel: null, ac: null, rubric: null, evidence: [], checks: null, flips: [], coverage: null, state: null, msTitle: '', step: 0, lat: 0, total: 0, done: false, err: '', round: 1, reused: false, pointers: [], parser: '', source: '', ...p })

// short concern names, numbered when a type repeats: "Clarity A", "Clarity B"
const STOP = new Set('the a an that this these those claim claims of to in on for and or is are was be it its unclear how whether why what paper authors author work method approach not no does do should would could only more less very some also'.split(' '))
export const concernNames = (concerns: any[]) => {
  const seen: Record<string, number> = {}, tot: Record<string, number> = {}
  const lab = (cc: any) => { const k = 'ct_' + cc.type, v = tr(NOW, k); return cc.type && v !== k ? v : cc.label }
  concerns = concerns.map((cc: any) => ({ ...cc, label: lab(cc) }))
  concerns.forEach((cc: any) => { tot[cc.label] = (tot[cc.label] || 0) + 1 })
  const words = (s: string) => { const w = (s || '').replace(/[^\w\s'-]/g, ' ').split(/\s+/).filter(x => x && !STOP.has(x.toLowerCase())).slice(0, 3).join(' '); return w ? w.charAt(0).toUpperCase() + w.slice(1) : '' }
  return concerns.map((cc: any) => NOW === 'en' && /^other$/i.test(cc.label || '') && words(cc.query || cc.text) ? words(cc.query || cc.text) : tot[cc.label] > 1 ? cc.label + ' ' + String.fromCharCode(65 + (seen[cc.label] = (seen[cc.label] ?? -1) + 1)) : cc.label)
}
const SYM: Record<string, string> = { resolved: '✓', partial: '◐', unresolved: '✕' }
const ptrName = (p: any) => ({ section: 'Section', table: 'Table', figure: 'Figure', equation: 'Eq.', theorem: 'Theorem', algorithm: 'Algorithm' } as any)[p.kind] + ' ' + p.label
const badPtr = (c: any) => (c?.pointers || []).some((p: any) => p.exists === false)

export const scrollToCard = (id: string) => { const el = document.getElementById(id); if (!el) return; const box = el.closest('.split-scroll'); if (box) box.scrollBy({ top: el.getBoundingClientRect().top - box.getBoundingClientRect().top - 12, behavior: 'smooth' }); else el.scrollIntoView({ block: 'start', behavior: 'smooth' }) }

// The Dojo loop at a glance: one tile per round, and a concern × round grid of the paper check.
export function Rounds({ turns, shown, onPick }: { turns: Turn[]; shown: string; onPick: (id: string) => void }) {
  const { t: tt } = useI()
  const canon = turns.find(x => x.done && x.concerns.length) || turns[0]   // the first finished round sets the concerns; later rounds reuse them
  const names = concernNames(canon?.concerns || [])
  const mixed = new Set(turns.map(x => x.mode || '')).size > 1
  const strip = useRef<HTMLDivElement>(null)
  useEffect(() => {   // keep the shown round in view when the strip overflows, without moving the page
    const box = strip.current, el = box?.querySelector('.round-tile.on') as HTMLElement | null; if (!box || !el) return
    if (el.offsetLeft < box.scrollLeft || el.offsetLeft + el.offsetWidth > box.scrollLeft + box.clientWidth) box.scrollTo({ left: el.offsetLeft - box.clientWidth + el.offsetWidth + 8, behavior: 'smooth' })
  }, [shown, turns.length])
  const anyBad = turns.some(x => (x.checks || []).some(badPtr))
  const sevOf = (ci: number) => canon?.checks?.find((c: any) => c.concern === ci)?.severity
  const order = names.map((_, ci) => ci).sort((a, b) => (SEV[sevOf(a)] ?? 2) - (SEV[sevOf(b)] ?? 2) || a - b)
  return (
    <div className="glass pane rise rounds">
      <div className="head-row"><h2 className="h">{tt('rounds')}</h2></div>
      <div ref={strip} className="round-tiles scroll" role="tablist" aria-label={tt('rounds')}>
        {turns.map((x, i) => {
          const r = x.checks ? x.checks.filter((c: any) => c.status === 'resolved').length : null, p = x.ac?.prob, d = x.ac?.delta
          return <button key={x.id} role="tab" aria-selected={x.id === shown} className={`round-tile ${x.id === shown ? 'on' : ''}`} onClick={() => onPick(x.id)}>
            <span className="rt-h">{tt('roundN', { n: i + 1 })}{i === turns.length - 1 && turns.length > 1 && <span className="pill">{tt('latest')}</span>}</span>
            {mixed && x.modeLabel && <span className="rt-m">{x.modeLabel}</span>}
            <span className="rt-a">{r == null ? (x.err ? tt('roundFailed') : <span className="spin text-ink3" />) : tt('answeredOf', { r, n: x.checks!.length })}</span>
            <span className="rt-p num" title={tt('raiseTip')}>{p != null ? tt('raisePct', { p: Math.round(p * 100) }) : ' '}{d != null && Math.round(d * 100) !== 0 && <span className={`pill ${d > 0 ? 'r' : 'k'}`}>{tt('ppDelta', { d: (d > 0 ? '+' : '') + Math.round(d * 100) })}</span>}</span>
          </button>
        })}
      </div>
      {names.length > 0 && <div className="scroll overflow-x-auto"><table className="round-grid">
        <thead><tr><th />{turns.map((x, i) => <th key={x.id} className={x.id === shown ? 'on' : ''}>{tt('roundShort', { n: i + 1 })}</th>)}</tr></thead>
        <tbody>{order.map(ci => [names[ci], ci] as const).flatMap(([nm, ci], k) => [...(sevOf(ci) === 'minor' && (k === 0 || sevOf(order[k - 1]) !== 'minor') ? [<tr key={'sep' + ci} className="sev-sep"><th colSpan={turns.length + 1}>{tt('sevMinor')}</th></tr>] : []), <tr key={ci} className={sevOf(ci) === 'minor' ? 'minor' : ''}>
          <th scope="row" title={canon.concerns[ci]?.query}>{nm}</th>
          {turns.map(x => { const c = x === canon || x.reused ? x.checks?.[ci] : undefined; return <td key={x.id} className={x.id === shown ? 'on' : ''}>
            {c ? <span className={'cell ' + c.status} title={tt(BADGE[c.status] || 'badgeNot') + (badPtr(c) ? ' · ' + tt('ptrMissingShort') : '')}>{SYM[c.status] || '·'}{badPtr(c) && <i>!</i>}</span> : <span className="cell">·</span>}
          </td> })}
        </tr>])}</tbody>
      </table></div>}
      <div className="round-key"><span><span className="cell resolved">✓</span>{tt('badgeAnswered')}</span><span><span className="cell partial">◐</span>{tt('badgePartly')}</span><span><span className="cell unresolved">✕</span>{tt('badgeNot')}</span>{anyBad && <span><span className="cell"><i>!</i></span>{tt('ptrMissingShort')}</span>}</div>
    </div>
  )
}

const STEPS = ['s1', 's2', 's3', 's4']
const SEV: Record<string, number> = { major: 0, minor: 1 }   // undefined (tagging failed) sorts last
const ST: Record<string, string> = { resolved: 'r', partial: 'k', unresolved: 'x' }

function status(u: any, t: (k: string) => string): [string, string] {
  const c = u.score_change
  if (c === 'raised') return ['raised', t('stRaised')]
  if (c === 'unchanged') return ['kept', t('stKept')]
  if (c === 'lowered') return ['lowered', t('stLowered')]
  return ['none', t('stUnknown')]
}

type Thread = { reviewer: string; day: string; rating: string; review: [string, string][]; scores: [string, string][]; discussion: { who: string; day: string; text: string }[]; url: string } | { error: string }
const TH = new Map<string, Promise<Thread>>()
const loadThread = (uid: string) => { if (!TH.has(uid)) TH.set(uid, fetch('/api/thread?uid=' + encodeURIComponent(uid)).then(r => r.json()).catch(() => ({ error: 'net' }))); return TH.get(uid)! }
function useThread(uid: string, on: boolean) {
  const [d, setD] = useState<Thread | null>(null)
  useEffect(() => { if (on && !d) loadThread(uid).then(setD) }, [on, uid])
  return d
}

function Disc({ open, children }: { open: boolean; children: React.ReactNode }) {
  const [ever, setEver] = useState(open)
  useEffect(() => { if (open) setEver(true) }, [open])
  return <div className="disc" data-open={open}><div>{ever && children}</div></div>
}

// thread text carries markdown marks; show it as plain prose
const plain = (s: string) => s.replace(/\*{2,3}|__|^#{1,6}\s*/gm, '').replace(/(^|\s)\*(\S[^*\n]*?)\*(?=\s|$|[.,;:?!])/g, '$1$2').replace(/\n{3,}/g, '\n\n')

const chev = (o: boolean, s = 12) => <Icon n="chevron-down" s={s} style={{ transform: o ? 'rotate(180deg)' : 'none', flex: 'none', transition: 'transform .2s' }} />

function Prec({ u, j, ci, flash }: any) {
  const { t } = useI()
  const [src, setSrc] = useState(false), [openR, setOpenR] = useState(false), [openD, setOpenD] = useState(false)
  const d = useThread(u.uid, openR || openD)
  const [st, label] = status(u, t)
  const strats: string[] = (u.strategies || []).slice(0, 3).map(nice)
  const ok = d && !('error' in d) ? d : null
  const fail = !!d && 'error' in d
  const loading = (openR || openD) && !d
  return (
    <article id={`p-${ci}-${j}`} className={`prec ${flash ? 'flash' : ''}`}>
      <div className="prec-top">
        <span className={`prec-st ${st}`}>{label}</span>
        <span className="prec-v">{venueY(u)}</span>
        <span className="flex-1" />
        <button className="prec-more" aria-expanded={src} onClick={() => setSrc(!src)}>{src ? t('hideSource') : t('viewSource')}{chev(src)}</button>
      </div>
      <p className="prec-q">{u.concern}</p>
      <p className="prec-a">{u.response}</p>
      <Disc open={src}>
        <div className="prec-src">
          {strats.length > 0 && <div className="mb-2 flex flex-wrap items-center gap-1.5">{strats.map((x: string) => <span key={x} className="pill">{x}</span>)}</div>}
          <div className="flex flex-wrap items-center gap-2">
            <button className="chip" aria-expanded={openR} onClick={() => setOpenR(!openR)}>{openR ? t('hideReview') : t('viewReview')}{chev(openR)}</button>
            <button className="chip" aria-expanded={openD} onClick={() => setOpenD(!openD)}>{openD ? t('hideThread') : t('viewThread')}{chev(openD)}</button>
            <a className="chip no-underline" href={`https://openreview.net/forum?id=${encodeURIComponent(u.paper)}`} target="_blank" rel="noopener">{t('openreview')}<Icon n="external" s={12} /></a>
          </div>
          <Disc open={openR}>
            <div className="prec-full scroll">
              {loading && <Sk n={3} />}
              {fail && <p className="m-0">{t('loadFail')}</p>}
              {ok && <>
                <div className="prec-sc">{[...(ok.rating ? [[t('finalRating'), ok.rating]] : []), ...ok.scores.filter(x => !/^(recommendation|rating|overall.*|score|code of .*|flag for ethics.*|details of ethics.*)$/i.test(x[0]))].map(([k, v]) => <span key={k}>{k}: <b>{v}</b></span>)}</div>
                {ok.review.map(([k, v]) => <div key={k} className="mt-3"><div className="prec-fk">{k}</div><div className="prec-ft">{plain(v)}</div></div>)}
              </>}
            </div>
          </Disc>
          <Disc open={openD}>
            <div className="prec-full scroll">
              {loading && <Sk n={3} />}
              {fail && <p className="m-0">{t('loadFail')}</p>}
              {ok && (ok.discussion.length ? ok.discussion.map((m, i) => <div key={i} className={`prec-msg ${m.who}`}><div className="prec-fk">{t('who_' + m.who)} · {m.day}</div><div className="prec-ft">{plain(m.text)}</div></div>) : <p className="m-0">{t('noThread')}</p>)}
            </div>
          </Disc>
        </div>
      </Disc>
    </article>
  )
}

// One card for the draft against the paper: a badge per concern, the draft quote, and the paper passages found for it.
const BADGE: Record<string, string> = { resolved: 'badgeAnswered', partial: 'badgePartly', unresolved: 'badgeNot' }
// the paper pill of a concern row: a cited location the paper lacks, a location that cannot be checked in a text-only parse, or where the paper speaks to it
function paperPill(c: any, pass: any[], tt: (k: string, p?: any) => string): [string, string] | null {
  const miss = (c.pointers || []).find((p: any) => p.exists === false)
  if (miss) return ['x', tt('ptrMissing', { x: ptrLoc(miss) })]
  const unk = (c.pointers || []).find((p: any) => p.exists == null)
  if (unk) return ['', tt('ptrUnknown', { x: ptrLoc(unk) })]
  const ok = (c.pointers || []).find((p: any) => p.exists)
  const top = pass[0]
  if (ok) return ['r', tt('ptrFound', { x: ptrLoc(ok) })]
  if (top && top.page != null) return ['', tt('paperAt', { n: top.page })]
  return null
}

// passages that hold a location the reply cites come first
const rankPass = (pass: any[], ptrs: any[]) => { const keys = ptrs.filter((p: any) => p.exists).map((p: any) => (ptrName(p)).toLowerCase()); if (!keys.length) return pass; const hit = (p: any) => keys.some(k => [...(p.anchors || []), p.section || '', (p.text || '').slice(0, 400)].join(' ').toLowerCase().includes(k)); return [...pass.filter(hit), ...pass.filter(p => !hit(p))] }
function Quote({ text }: { text: string }) {
  const { t: tt } = useI(); const [o, setO] = useState(false); const long = text.length > 320
  return <><blockquote title={tt('dQuote')}><span className={!o && long ? 'clamp3' : ''}>{text}</span></blockquote>{long && <button className="prec-more mb-1" onClick={() => setO(!o)}>{o ? tt('less') : tt('quoteMore')}{chev(o)}</button>}</>
}

function Check({ checks, flips, evidence, coverage, names, concerns, done, active, onPick, pointers, parser, reused }: { checks: any[] | null; flips: any[]; evidence: any[][]; coverage: any; names: string[]; concerns: any[]; done: boolean; active: number; onPick: (i: number) => void; pointers: any[]; parser: string; reused: boolean }) {
  const { t: tt } = useI()
  // the first concern that needs attention starts open: a missing location first, then anything not answered
  const sorted = checks ? [...checks].sort((a: any, b: any) => (SEV[a.severity] ?? 2) - (SEV[b.severity] ?? 2)) : null
  const first = sorted ? (sorted.find((c: any) => badPtr(c) && c.severity !== 'minor') || sorted.find((c: any) => c.status !== 'resolved' && c.severity !== 'minor') || sorted.find((c: any) => badPtr(c)))?.concern ?? null : null
  const [minorOpen, setMinorOpen] = useState(false)
  const [open, setOpen] = useState<number | null | undefined>(undefined)
  const [ev, setEv] = useState<number | null>(null)
  const cur = open === undefined ? first : open
  if (!checks) return <div className="glass pane rise"><h2 className="h">{tt('diag')}</h2><div className="mt-3">{done ? <p className="m-0 text-[0.875rem]">{tt('dFailed')}</p> : <Sk n={3} />}</div></div>
  const r = checks.filter(c => c.status === 'resolved').length
  return (
    <div className="glass pane rise">
      <div className="head-row"><h2 className="h">{tt('diag')}</h2></div>
      <div className="diag-score">
        <b className="num">{tt('dCoverMain', { r, n: checks.length })}</b>
        <div className="diag-bar">{checks.map((c: any) => <i key={c.concern} className={c.status} />)}</div>
      </div>
      {pointers.length > 0 && <div className="mt-2.5 flex flex-wrap items-center gap-1.5 text-[0.8125rem] text-ink2"><span>{tt('replyCites')}</span>
        {pointers.map((p: any, i: number) => <button key={i} className={`pill ${p.exists === false ? 'x' : p.exists ? 'r' : ''}`} title={p.exists === false ? tt('ptrMissingTip') : p.exists == null ? tt('ptrUnknownTip') : tt('ptrFoundTip')} onClick={() => gotoPaper({ kind: p.kind, label: p.label })}>{p.exists === false ? '✕ ' : p.exists ? '✓ ' : '? '}{ptrLoc(p)}</button>)}
      </div>}
      {(() => {
        const grouped = checks.some((c: any) => c.severity)
        const row = (c: any) => {
          const isOpen = cur === c.concern, f = flips.find((x: any) => x.concern === c.concern), pass: any[] = rankPass(evidence?.[c.concern] || [], c.pointers || [])
          const cc = concerns[c.concern], pp = paperPill(c, pass, tt)
          return (
            <li key={c.concern} data-on={active === c.concern}>
              <button aria-expanded={isOpen} onClick={() => { setOpen(isOpen ? null : c.concern); onPick(c.concern) }}>
                <span className={'pill ' + ST[c.status]}>{tt(BADGE[c.status] || 'badgeNot')}</span>
                {f && <span className="pill flip" title={tt('flipTip') + ': ' + tt('sh_' + f.before) + ' → ' + tt('sh_' + f.after)}><span className={'cell ' + f.before}>{SYM[f.before]}</span>→<span className={'cell ' + f.after}>{SYM[f.after]}</span></span>}
                <span className="min-w-0 flex-1 truncate">{names[c.concern] && <b className="mr-2 font-semibold">{names[c.concern]}</b>}{isOpen ? null : cc?.query || cc?.text}</span>
                {pp && <span className={`pill paper-pill ${pp[0]}`}>{pp[1]}</span>}
                {chev(isOpen, 13)}
              </button>
              <Disc open={isOpen}><div className="diag-detail">
                {(cc?.query || cc?.text) && <p>{cc.query || cc.text}</p>}
                {c.quote ? <Quote text={c.quote} /> : c.status === 'unresolved' ? <p>{tt('dNoQuote')}</p> : null}
                {pass.length > 0 && <>
                  <div className="lbl mt-3 mb-1">{tt('inYourPaper')}</div>
                  {[pass[0], ...(ev === c.concern ? pass.slice(1) : [])].map((p: any, i: number) => <div key={i} className="prec-full scroll !mt-2">
                    <div className="prec-fk">{[p.page != null ? tt('pageN', { n: p.page }) : '', p.section, ...(p.anchors || [])].filter(Boolean).join(' · ')}{p.idx != null && <button className="linkbtn ml-2 !text-[0.75rem]" onClick={() => gotoPaper({ kind: '', label: '', idx: p.idx })}>{tt('readerShow')}</button>}</div>
                    <div className="prec-ft">{plainMd(p.text)}</div></div>)}
                  {pass.length > 1 && <button className="prec-more mt-2" aria-expanded={ev === c.concern} onClick={() => setEv(ev === c.concern ? null : c.concern)}>{ev === c.concern ? tt('showFewer') : tt('morePassages', { n: pass.length - 1 })}{chev(ev === c.concern)}</button>}
                </>}
              </div></Disc>
            </li>)
        }
        if (!grouped) return <ul className="diag-list">{checks.map(row)}</ul>
        const G = (k: string) => checks.filter((c: any) => (c.severity || 'other') === k)
        const head = (k: string, list: any[]) => tt('sevHead_' + k, { n: list.length, r: list.filter((c: any) => c.status === 'resolved').length })
        return <>{['major', 'minor', 'other'].map(k => { const list = G(k); if (!list.length) return null
          const fold = k === 'minor', op = !fold || minorOpen || list.some((c: any) => c.concern === open)
          return <div key={k} className="sev-group">
            {fold ? <button className="sev-head" aria-expanded={op} onClick={() => setMinorOpen(!op)}>{head(k, list)}{chev(op, 12)}</button> : <div className="sev-head">{head(k, list)}</div>}
            {op && <ul className="diag-list !mt-0">{list.map(row)}</ul>}
          </div> })}</>
      })()}
    </div>
  )
}

// reviewer simulation: the simulated review is long, so it stays folded under the one-line conclusion
// Paper passages come from MinerU Markdown: drop the bold and heading marks so they read as plain text.
const plainMd = (x: any) => String(x ?? '').replace(/\*\*(.+?)\*\*/g, '$1').replace(/__(.+?)__/g, '$1').replace(/^#{1,6}\s+/gm, '')

function FullReview({ text, tt }: { text: string; tt: (k: string, v?: any) => string }) {
  const [open, setOpen] = useState(false)
  return <div className="mt-2">
    <button className="linkbtn inline-flex items-center gap-1 text-[0.8125rem]" aria-expanded={open} onClick={() => setOpen(!open)}>{tt(open ? 'simRevHide' : 'simRevShow')}{chev(open)}</button>
    {open && <div lang="en" className="mt-2 max-h-[22rem] overflow-y-auto whitespace-pre-line rounded-xl bg-[var(--g-pill)] px-3.5 py-3 text-[0.8125rem] leading-relaxed text-ink2">{text}</div>}
  </div>
}

export function TurnView({ t, onRetry, onEdit, onFixKey, split, editor, top, reader }: { t: Turn; onRetry: () => void; onEdit?: () => void; onFixKey?: () => void; split?: boolean; editor?: React.ReactNode; top?: React.ReactNode; reader?: React.ReactNode }) {
  const { t: tt, s: S } = useI()
  const [active, setActive] = useState(0)
  const [more, setMore] = useState(false)
  const [flash, setFlash] = useState('')
  const [draftOpen, setDraftOpen] = useState(false)
  const [revOpen, setRevOpen] = useState(false)
  const [openQ, setOpenQ] = useState<Record<string, boolean>>({})
  const [panelOpen, setPanelOpen] = useState(true)
  const [crewOpen, setCrewOpen] = useState(false)   // the panel's reviewers fold under the verdict so the paper check stays near the top
  const [precOpen, setPrecOpen] = useState(t.round <= 1)   // precedents do not change across rounds: folded from Round 2 on
  useEffect(() => { if (t.concerns.length && active >= t.concerns.length) setActive(0) }, [t.concerns.length])
  useEffect(() => {
    const h = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement; if (el.matches('textarea,input,select') || e.metaKey || e.ctrlKey) return
      if (/^[1-9]$/.test(e.key) && +e.key <= t.concerns.length && (split || !t.followUp)) setActive(+e.key - 1)
    }
    document.addEventListener('keydown', h); return () => document.removeEventListener('keydown', h)
  }, [t.concerns.length, t.followUp, split])

  const nodes = useMemo(() => {
    const txt = t.review, out: any[] = []; let last = 0
    t.spans.forEach(([a, b, i], k) => { out.push(txt.slice(last, a)); out.push(<mark key={'m' + k} className={'rv' + (i === active ? ' on' : '')} onClick={() => setActive(i)}>{txt.slice(a, b)}</mark>); last = b })
    out.push(txt.slice(last)); return out
  }, [t.review, t.spans, active])

  const singleT = t.kind === 'single' || (!!t.panel && !Object.keys(t.panel).length)
  const vals = t.panel ? Object.values(t.panel).filter((x: any) => x.prob != null).map((x: any) => x.prob as number) : []
  const hold = vals.filter(p => p < 0.5).length
  const ps = t.precs[active], c = t.concerns[active]
  const names: string[] = concernNames(t.concerns)
  const raisedN = (i: number) => (t.precs[i] || []).filter((p: any) => p.score_change === 'raised').length

  const jump = (ci: number, pi: number) => {
    setActive(ci); if (pi >= S.precOpen) setMore(true)
    setTimeout(() => { const el = document.getElementById(`p-${ci}-${pi}`); if (el) { const box = el.closest('.split-scroll')
      // scroll the results panel only: scrollIntoView would also shift the page and cut off what sits on top
      if (box) box.scrollBy({ top: el.getBoundingClientRect().top - box.getBoundingClientRect().top - Math.max(12, (box.clientHeight - el.offsetHeight) / 2), behavior: 'smooth' })
      else el.scrollIntoView({ block: 'center', behavior: 'smooth' })
      setFlash(`p-${ci}-${pi}`); setTimeout(() => setFlash(''), 1300) } }, pi >= S.precOpen ? 300 : 60)
  }
  const reviewText = <div className="whitespace-pre-wrap text-[0.9375rem] leading-[1.75]">{t.spans.length ? nodes : t.review}</div>

  const results = <>
    {!t.done && !t.err && <div className="flex" role="status"><span className="chip !cursor-default"><span className="spin text-acc" />{tt(STEPS[Math.min(t.step, STEPS.length - 1)])}</span></div>}

    {top}

    {S.showPanel && <div id={'sim-' + t.id} className="glass rise">
      <button className="panel-head" aria-expanded={panelOpen} onClick={() => setPanelOpen(!panelOpen)}>
        <span className="flex shrink-0 flex-col items-start whitespace-nowrap"><span className="h">{tt('verdict')}</span>{t.modeLabel && <span className="text-[0.75rem] font-normal text-ink3">{t.modeLabel}</span>}</span>
        <span className="flex min-w-0 flex-1 flex-wrap items-center justify-end gap-1.5">
        {t.ac?.prob != null && <span className={`pill ${t.ac.prob < 0.5 ? 'k' : 'r'}`} title={tt('raiseTip')}>{tt('acProb', { p: Math.round(t.ac.prob * 100) })}</span>}{t.ac?.delta != null && <span className={`pill ${t.ac.delta > 0 ? 'r' : t.ac.delta < 0 ? 'k' : ''}`}>{tt('acDelta', { d: (t.ac.delta > 0 ? '+' : '') + Math.round(t.ac.delta * 100), n: t.vs || Math.max(1, t.round - 1) })}</span>}
        {vals.length > 1 ? <span className={`pill ${hold ? 'k' : 'r'}`}>{tt('stillHold', { h: hold, m: vals.length })}</span> : vals.length ? <span className={`pill ${hold ? 'k' : 'r'}`}>{tt('crewOne', { s: hold ? tt('holds') : tt('softens') })}</span> : !t.ac && !t.err && <span className="spin text-ink3" />}
        </span>
        {chev(panelOpen, 14)}
      </button>
      <Disc open={panelOpen}><div className="px-[1.4rem] pb-4">
        {t.mode && tt('mhow_' + t.mode) !== 'mhow_' + t.mode && <div className="mb-3 flex items-center gap-1.5 text-[0.75rem] leading-snug text-ink3"><ModeIcon name={t.mode} s={14} /><span>{tt('mhow_' + t.mode)}</span></div>}
        {t.ac?.verdict && <div className="mb-3"><div className="meta-h flex flex-wrap items-center gap-2 text-[0.8125rem] font-semibold">{singleT ? null : tt('metaReview')}{t.ac.resolution && <span className="pill">{tt('res_' + t.ac.resolution) === 'res_' + t.ac.resolution ? t.ac.resolution : tt('res_' + t.ac.resolution)}</span>}</div><Verdict text={locVerdict(NOW, t.ac.verdict)} />{t.ac.review && <FullReview text={t.ac.review} tt={tt} />}</div>}
        {singleT ? (!t.ac && !t.err ? <Sk n={2} /> : null) : t.panel && Object.keys(t.panel).length && !crewOpen ? <div className="border-t border-line pt-2.5"><button className="linkbtn text-[0.8125rem]" onClick={() => setCrewOpen(true)}>{tt('showCrew', { n: Object.keys(t.panel).length })}{chev(false)}</button></div> : t.panel ? <div className="crew">{Object.entries(t.panel).map(([k, v]: any) => {
          const full = locVerdict(NOW, v.reaction || ''), short = shorten(full, 320), can = short !== full.trim(), op = !!openQ[k]
          return <div key={k} className="border-t border-line py-3">
            <div className="flex items-center gap-2"><span className="text-[0.8125rem] font-semibold">{tt(k) === k ? k : tt(k)}</span>{v.prob != null && <span className={`pill ${v.prob < 0.5 ? 'k' : 'r'}`}>{v.prob < 0.5 ? tt('holds') : tt('softens')}</span>}</div>
            <p className="mt-1.5 mb-0 text-[0.875rem] leading-relaxed">{op ? full : short}{can && <button className="linkbtn ml-2 text-[0.75rem]" onClick={() => setOpenQ({ ...openQ, [k]: !op })}>{op ? tt('less') : tt('more')}</button>}</p>
          </div>
        })}</div> : <Sk n={2} />}
      </div></Disc>
    </div>}

    {S.showScore && <Check checks={t.checks} flips={t.flips} evidence={t.evidence} coverage={t.coverage} concerns={t.concerns} names={names} done={t.done} active={active} onPick={i => { setActive(i); setMore(false) }} pointers={t.pointers || []} parser={t.parser || ''} reused={!!t.reused} />}

    <div className="glass pane rise !pb-3">
      <button className="panel-head !px-0 !py-0" aria-expanded={precOpen} onClick={() => setPrecOpen(!precOpen)}><span className="h">{tt('precedents')}</span><span className="flex-1" />{!precOpen && t.reused && <span className="text-[0.8125rem] text-ink3">{tt('precSame')}</span>}{chev(precOpen, 14)}</button>
      <Disc open={precOpen}><div>
      {t.concerns.length > 1 && <div className="mt-3 mb-3.5 flex flex-wrap gap-2" role="tablist">
        {t.concerns.map((cc: any, i: number) => <button key={i} role="tab" aria-selected={i === active} title={cc.query} className={`chip ${i === active ? 'on' : ''}`} onClick={() => { setActive(i); setMore(false) }}>{names[i]}{t.precs[i] && raisedN(i) > 0 && <span className="up num">↑{raisedN(i)}</span>}</button>)}
      </div>}
      {c && ps ? <div className={t.concerns.length > 1 ? '' : 'mt-3'}>
        {ps.slice(0, more ? ps.length : S.precOpen).map((u: any, j: number) => <Prec key={u.uid} u={u} j={j} ci={active} flash={flash === `p-${active}-${j}`} />)}
        {ps.length > S.precOpen && <div className="border-t border-line pt-2"><button className="btn !px-0 !text-acc hover:!bg-transparent" onClick={() => setMore(!more)}>{more ? tt('showFewer') : tt('showMore', { n: ps.length - S.precOpen })}{chev(more)}</button></div>}
      </div> : t.err ? null : <div className="mt-2 pb-2"><Sk n={4} /></div>}
      </div></Disc>
    </div>

    {t.err && <div className="glass flex items-center gap-3 px-5 py-3.5 text-[0.875rem] text-err"><Icon n="warning" s={16} /><span className="flex-1">{t.err}{/40[13]/.test(t.err) && <span className="mt-1 block text-[0.8125rem] text-ink2">{tt('keyHint')}</span>}</span>{/40[13]/.test(t.err) && onFixKey && <button className="chip shrink-0" onClick={onFixKey}>{tt('addKey')}</button>}<button className="linkbtn" onClick={onRetry}>{tt('retry')}</button></div>}
  </>

  // wide screens: the review and the draft stay on the left while the results scroll on the right
  if (split) return (
    <div className={'split' + (reader ? ' three' : '')}>
      <div className="split-l">
        <div className="glass pane rise split-review">
          <div className="pb-2.5"><h2 className="h">{tt('reviewLabel')}</h2></div>
          <div className="scroll min-h-0 overflow-y-auto">{reviewText}</div>
        </div>
        {editor}
      </div>
      <div className="split-mid" aria-hidden="true"><span><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round"><path d="M5 12h14M13 6l6 6-6 6" /></svg></span></div>
      <div className="split-r">
        <div className="split-scroll scroll"><div className="space-y-4">{results}</div></div>
      </div>
      {reader && <div className="reader-col" style={{ gridColumn: 5 }}>{reader}</div>}
    </div>
  )

  return (
    <div className="space-y-4">
      {/* the user's turn */}
      <div className="flex justify-end">
        <div className="glass rise user-turn w-full max-w-[90%] px-5 py-4">
          {t.followUp
            ? <><div className="lbl mb-2">{tt('roundReply', { n: t.round })}{t.source && t.source !== 'demo' && <span className="ml-2 normal-case">· {tt('src_' + t.source)}</span>}</div><div className="scroll fld-fade max-h-56 overflow-y-auto whitespace-pre-wrap text-[0.9375rem] leading-[1.7]">{t.draft}</div>{onEdit && <button className="linkbtn mt-2 text-[0.8125rem]" onClick={onEdit}>{tt('editRerun')}</button>}</>
            : <>
              <div className="lbl mb-1.5">{tt('reviewLabel')}</div>
              <div className={t.review.length > 600 && !revOpen ? 'rev-fold' : ''}>{reviewText}</div>
              {t.review.length > 600 && <button className="prec-more mt-1" aria-expanded={revOpen} onClick={() => setRevOpen(!revOpen)}>{revOpen ? tt('less') : tt('expand')}{chev(revOpen)}</button>}
              {t.hasDraft && <div className="mt-3 border-t border-line pt-2.5">
                <button className="prec-more" aria-expanded={draftOpen} onClick={() => setDraftOpen(!draftOpen)}>{tt('roundReply', { n: t.round })}{t.source && t.source !== 'demo' && ' · ' + tt('src_' + t.source)}{chev(draftOpen)}</button>
                {draftOpen && <div className="scroll rise mt-2 max-h-64 overflow-y-auto whitespace-pre-wrap text-[0.875rem] leading-[1.7]">{t.draft}</div>}
                {draftOpen && onEdit && <button className="linkbtn mt-2 text-[0.8125rem]" onClick={onEdit}>{tt('editRerun')}</button>}
              </div>}
            </>}
        </div>
      </div>

      {/* the assistant's turn */}
      {results}
    </div>
  )
}

// the verdict text: the first sentence stands out, a long review (Liang et al., AgentReview) folds after a few lines
function Verdict({ text }: { text: string }) {
  const { t: tt } = useI(); const [o, setO] = useState(false)
  const s = (text || '').replace(/\*\*/g, '').replace(/^[ \t]*[-*][ \t]+/gm, '• ').trim(), m = s.match(/^.{10,200}?[.!?](\s|$)/), head = m ? m[0].trim() : s, rest = m ? s.slice(m[0].length).trim() : ''
  const long = rest.length > 280
  return <>
    <p className="mt-1 mb-0 text-[0.9375rem] font-medium leading-relaxed">{head}</p>
    {rest && <p className="mt-1 mb-0 whitespace-pre-line text-[0.875rem] leading-relaxed text-ink2"><span className={!o && long ? 'clamp3' : ''}>{rest}</span></p>}
    {long && <button className="prec-more mt-1" onClick={() => setO(!o)}>{o ? tt('less') : tt('quoteMore')}{chev(o)}</button>}
  </>
}
