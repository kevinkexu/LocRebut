import type React from 'react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Lens } from './Lens'
import { Ctx, loadSettings, locMsg, setNow, tr, type Settings } from './i18n'
import { ModelPicker, type Sel } from './ModelPicker'
import { ModePicker, modeLabel } from './ModePicker'
import { Rounds, TurnView, newTurn, type Turn } from './Results'
import { SettingsModal } from './Settings'
import { RowMenu } from './RowMenu'
import { KeyModal, loadKey, saveKey } from './KeyModal'
import { Icon, LS, Logo, post, uid } from './ui'
import { gotoPaper } from './PaperReader'
import { PdfReader } from './PdfReader'

type Ms = { manuscript_id: string; title: string; parser: string; chunks: number; anchors?: Record<string, number>; outline?: string[]; name?: string }
type Ex = { name: string; title?: string; url?: string; draft?: string; revision?: string; ms?: string }
type Chat = { id: string; title: string; ts: number; turns: Turn[]; named?: boolean; ms?: Ms; ex?: Ex }

// placeholder until the model names the chat: the first words of the review
const firstWords = (review: string) => { const s = review.replace(/\s+/g, ' ').trim(); return s.length > 36 ? s.slice(0, 34).trim() + '…' : s || 'New chat' }
const askTitle = async (model: any, review: string, lang: string): Promise<string> => { try { return (await post('/api/title', { model, review, lang })).title || '' } catch { return '' } }
const day = (d: number) => new Date(d).setHours(0, 0, 0, 0)
const groupOf = (ts: number) => { const n = Math.round((day(Date.now()) - day(ts)) / 864e5); return n <= 0 ? 'today' : n === 1 ? 'yesterday' : n < 7 ? 'prev7' : 'older' }
const MAX_ROUND = 20
const WIDTH = { narrow: '44rem', normal: '49rem', wide: '60rem' }

function AutoTA({ value, maxH, tref, ...p }: React.TextareaHTMLAttributes<HTMLTextAreaElement> & { maxH: number; tref?: React.RefObject<HTMLTextAreaElement | null> }) {
  const r = useRef<HTMLTextAreaElement | null>(null)
  useEffect(() => { const e = r.current; if (!e) return; e.style.height = 'auto'; e.style.height = Math.min(e.scrollHeight + 2, maxH * (parseFloat(getComputedStyle(document.documentElement).fontSize) || 16)) + 'px' }, [value, maxH])
  return <textarea ref={e => { r.current = e; if (tref) tref.current = e }} value={value} {...p} />
}
const download = (name: string, text: string, type: string) => { const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([text], { type })); a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 2000) }

const chev = (o: boolean, s = 12) => <Icon n="chevron-down" s={s} style={{ transform: o ? 'rotate(180deg)' : 'none', flex: 'none', transition: 'transform .2s' }} />
export default function App() {
  const [S, setS] = useState<Settings>(loadSettings)
  const set = useCallback((p: Partial<Settings>) => setS(s => { const n = { ...s, ...p }; LS.set('rd.settings', n); return n }), [])
  setNow(S.lang)
  const t = useCallback((k: string, p?: Record<string, string | number>) => tr(S.lang, k, p), [S.lang])
  const ctx = useMemo(() => ({ t, s: S, set }), [t, S, set])

  const [cfg, setCfg] = useState<any>(null)
  const [status, setStatus] = useState<any>(null)
  const [sel, setSel] = useState<Sel>({ id: '', spec: null, label: '…' })
  const [pickOpen, setPickOpen] = useState(false)
  const [modeOpen, setModeOpen] = useState(false)
  const [modeSaved, setModeSaved] = useState<string>(() => LS.get('rd.mode') || '')
  const modes = cfg?.modes || []
  const mode = (modes.find((m: any) => m.name === modeSaved) || modes.find((m: any) => m.default) || modes[0])?.name || ''
  const pickMode = (n: string) => { setModeSaved(n); LS.set('rd.mode', n) }
  const [pickConnect, setPickConnect] = useState(false)
  const [ownKey, setOwnKey] = useState(loadKey)
  const [keyOpen, setKeyOpen] = useState(false)
  const [chats, setChats] = useState<Chat[]>(() => (LS.get('rd.chats') || []).filter((c: Chat) => c?.turns?.length))
  const [cur, setCur] = useState<string | null>(null)
  const box = LS.get('rd.box') || {}
  const [input, setInput] = useState<string>(box.input || '')
  const [draft, setDraft] = useState<string>(box.draft || '')
  const [ms, setMs] = useState<Ms | null>(null)
  const [exSel, setExSel] = useState<Ex | null>(null)   // the built-in example loaded on the start screen, if any
  const [msBusy, setMsBusy] = useState(false)
  const [msErr, setMsErr] = useState('')
  const pdfRef = useRef<HTMLInputElement>(null)
  const pdfUrls = useRef<Record<string, string>>({})   // blob URLs of the PDFs uploaded in this tab, by manuscript id
  const [busy, setBusy] = useState(false)
  const [side, setSide] = useState(() => typeof window === 'undefined' || window.innerWidth >= 1760)
  const [phone, setPhone] = useState(() => typeof window !== 'undefined' && window.innerWidth < 768)
  useEffect(() => { const mq = window.matchMedia('(max-width: 767px)'); const f = () => setPhone(mq.matches); mq.addEventListener('change', f); return () => mq.removeEventListener('change', f) }, [])
  const [revOpen, setRevOpen] = useState(false)
  const [draftOpen2, setDraftOpen2] = useState(false)
  const [dockPin, setDockPin] = useState(false)   // phone: the results dock shows the critic and model only while the reply is being edited
  const [renaming, setRenaming] = useState<string | null>(null)
  const [query, setQuery] = useState('')
  const [settingsOpen, setSettingsOpen] = useState(false)
  const [toast, setToast] = useState('')
  const [drag, setDrag] = useState(false)
  const [far, setFar] = useState(false)
  const [taFocus, setTaFocus] = useState(false)
  const [dock, setDock] = useState(150)
  const [pick, setPick] = useState<string | null>(null)   // which draft version the split view shows; null means the latest
  const [wide, setWide] = useState(false)
  const [three, setThree] = useState(false)   // room for the paper reader beside the results
  const [readerOpen, setReaderOpen] = useState(false)
  const mainRo = useRef<ResizeObserver | null>(null)
  const mainRef = useCallback((e: HTMLElement | null) => { mainRo.current?.disconnect(); if (!e) return; mainRo.current = new ResizeObserver(() => { setWide(e.offsetWidth >= 960); setThree(e.offsetWidth >= 1180) }); mainRo.current.observe(e) }, [])
  const dockRo = useRef<ResizeObserver | null>(null)
  const dockRef = useCallback((e: HTMLDivElement | null) => { dockRo.current?.disconnect(); if (!e) return; dockRo.current = new ResizeObserver(() => setDock(e.offsetHeight)); dockRo.current.observe(e) }, [])
  const abort = useRef<AbortController | null>(null)
  const scroller = useRef<HTMLDivElement>(null)
  const taRef = useRef<HTMLTextAreaElement>(null)
  const uploadPdf = async (f: File) => {
    setMsErr('')
    // checked here for a quick message; the server checks again
    const bad = !/\.pdf$/i.test(f.name) || (f.type && f.type !== 'application/pdf') ? t('pdfOnly')
      : f.size > 20e6 ? t('pdfTooBig') : f.size === 0 ? t('pdfOnly')
      : new TextDecoder().decode(await f.slice(0, 5).arrayBuffer()) !== '%PDF-' ? t('pdfOnly') : ''
    if (bad) { setMsErr(bad); return }
    setMsBusy(true); setMs(null)
    try {
      const j = await (await fetch('/api/manuscript', { method: 'POST', headers: { 'Content-Type': 'application/pdf' }, body: f })).json()
      if (j.error) throw new Error(j.error)
      pdfUrls.current[j.manuscript_id] = URL.createObjectURL(f)
      setMs({ ...j, name: f.name.replace(/[\u0000-\u001f\u007f<>]/g, '').slice(0, 80) })
    } catch (e: any) { setMsErr(t('msFail', { e: locMsg(S.lang, e.message || String(e)) })) }
    setMsBusy(false)
  }
  const useSample = async (id: string) => {
    setMsBusy(true); setMsErr('')
    try { const j = await (await fetch('/api/sample_ms/' + encodeURIComponent(id))).json(); if (j.error) throw new Error(j.error); setMs(j) } catch (e: any) { setMsErr(t('msFail', { e: locMsg(S.lang, e.message || String(e)) })) }
    setMsBusy(false)
  }

  // theme, size, language
  useEffect(() => {
    const mq = window.matchMedia('(prefers-color-scheme: dark)')
    const apply = () => { document.documentElement.dataset.theme = S.theme === 'system' ? (mq.matches ? 'dark' : 'light') : S.theme }
    apply(); mq.addEventListener('change', apply); return () => mq.removeEventListener('change', apply)
  }, [S.theme])
  useEffect(() => { document.documentElement.dataset.size = S.size; document.documentElement.lang = S.lang === 'zh' ? 'zh-CN' : S.lang }, [S.size, S.lang])
  useEffect(() => { const k = setTimeout(() => LS.set('rd.chats', chats.slice(0, 40).map(c => ({ ...c, turns: c.turns.map(x => ({ ...x, err: x.done ? '' : x.err })) }))), 400); return () => clearTimeout(k) }, [chats])
  useEffect(() => { if (cur) return; const k = setTimeout(() => LS.set('rd.box', { input, draft }), 400); return () => clearTimeout(k) }, [input, draft, cur])
  useEffect(() => { if (!toast) return; const k = setTimeout(() => setToast(''), 2200); return () => clearTimeout(k) }, [toast])

  useEffect(() => { (async () => {
    setCfg(await (await fetch('/api/config')).json())
    const s = await (await fetch('/api/status')).json(); setStatus(s)
    const saved = LS.get('rd.sel'); const first = s.presets.find((p: any) => p.up) || s.presets[0]
    if (saved?.id?.startsWith('p:') && s.presets.some((p: any) => 'p:' + p.name === saved.id)) setSel({ id: saved.id, spec: saved.spec, label: saved.label })
    else if (saved?.id?.startsWith('s:') && s.server?.models?.includes(saved.label)) setSel({ id: saved.id, spec: saved.spec, label: saved.label })
    else if (saved?.id?.startsWith('e:')) { const e = LS.get('rd.ep') || {}; if (e.base_url) setSel({ id: saved.id, label: saved.label, spec: { conn: { base_url: e.base_url, api_key: e.remember ? localStorage.getItem('rd.key') || '' : '', model: saved.label, extra: '' } } }) }
    else if (first) setSel({ id: 'p:' + first.name, spec: { preset: first.name }, label: first.name })
    else if (s.server?.models?.length) setSel({ id: 's:' + s.server.models[0], spec: { server_model: s.server.models[0] }, label: s.server.models[0] })
    else setSel({ id: '', spec: null, label: t('chooseModel') })
  })() }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const name = (id: string, title: string) => { if (title) setChats(cs => cs.map(c => c.id === id && !c.named ? { ...c, title, named: true } : c)) }
  const backfilled = useRef(false)
  useEffect(() => {
    if (backfilled.current || !sel.spec || !status || status.need_key) return   // titles of old chats are not billed to a visitor
    backfilled.current = true
    ;(async () => { for (const c of chats.filter(c => !c.named).slice(0, 20)) name(c.id, await askTitle(sel.spec, c.turns[0].review, S.lang)) })()
  }, [sel.spec, status]) // eslint-disable-line react-hooks/exhaustive-deps

  // on a public deployment a preset runs on the visitor's own key, which goes with each request
  const keyed = !!status?.need_key && !!sel.spec?.preset
  const spec = useMemo(() => keyed ? { ...sel.spec, api_key: ownKey } : sel.spec, [keyed, sel.spec, ownKey])
  const fixKey = () => { if (keyed) setKeyOpen(true); else { setPickConnect(true); setPickOpen(true) } }

  const chat = chats.find(c => c.id === cur) || null
  const turns = chat?.turns || []
  const followUp = turns.length > 0
  const shown = turns.find(x => x.id === pick) || turns[turns.length - 1] || null
  // the editor holds the next reply: opening a session puts the latest round's reply there, ready to revise
  const latest = turns[turns.length - 1] || null
  useEffect(() => { if (latest) setInput(latest.draft) }, [cur]) // eslint-disable-line react-hooks/exhaustive-deps
  const nextRound = followUp ? turns.length + 1 : 1
  const unchanged = followUp && !!latest && input.trim() === latest.draft.trim() && (!latest.mode || !mode || latest.mode === mode)   // a new judge on the same reply is a new round too

  const patchTurn = (cid: string, tid: string, p: Partial<Turn>) => setChats(cs => cs.map(c => c.id !== cid ? c : { ...c, turns: c.turns.map(x => x.id !== tid ? x : { ...x, ...p }) }))

  const run = useCallback(async (retry?: { cid: string; turn: Turn }) => { setDockPin(false);
    if (busy) return
    if (!sel.spec) { setPickOpen(true); return }
    if (keyed && !ownKey) { setKeyOpen(true); return }
    let cid: string, review: string, dr: string, fu: boolean, m: Ms | null | undefined
    if (retry) { cid = retry.cid; review = retry.turn.review; dr = retry.turn.draft; fu = retry.turn.followUp; m = chats.find(c => c.id === cid)?.ms }
    else if (followUp) { cid = chat!.id; review = turns[0].review; dr = input.trim(); fu = true; m = chat!.ms }
    else { review = input.trim(); dr = draft.trim(); fu = false; cid = uid(); m = ms }
    if (!review || !dr || !m) return
    const ex = retry || fu ? chats.find(c => c.id === cid)?.ex : exSel || undefined
    const list0 = chats.find(c => c.id === cid)?.turns || []
    const at0 = retry ? list0.findIndex(x => x.id === retry.turn.id) : list0.length
    if (retry && at0 !== list0.length - 1) return   // only the latest round can be retried: later rounds were built on the earlier ones
    const source = ex && dr === ex.draft?.trim() ? 'demo' : ex && dr === ex.revision?.trim() ? 'authors' : ''
    const turn = retry ? { ...retry.turn, err: '', done: false, step: 0 } : newTurn({ id: uid(), review, draft: dr, hasDraft: true, label: sel.label, followUp: fu, msTitle: m.title, round: at0 + 1, source, vs: 0, mode, modeLabel: modeLabel(modes, mode) })
    if (retry) patchTurn(cid, turn.id, { err: '', done: false, step: 0 })
    else setChats(cs => cs.some(c => c.id === cid) ? cs.map(c => c.id === cid ? { ...c, ts: Date.now(), turns: [...c.turns, turn] } : c) : [{ id: cid, title: ex?.title || firstWords(review), named: !!ex?.title, ts: Date.now(), turns: [turn], ms: m!, ex }, ...cs])
    if (!retry && !fu && !ex?.title) { backfilled.current = true; askTitle(spec, review, S.lang).then(ti => name(cid, ti)) }
    setCur(cid); setPick(null); setInput(dr); setDraft(''); setMs(null); setExSel(null); setBusy(true); LS.set('rd.box', {})   // the editor keeps this round's reply, ready to revise
    setTimeout(() => document.getElementById('turn-' + turn.id)?.scrollIntoView({ block: 'start', behavior: 'smooth' }), 80)
    const up = (p: Partial<Turn>) => patchTurn(cid, turn.id, p)
    const ac = new AbortController(); abort.current = ac; let fin = false
    const earlier = list0.slice(0, at0).filter(x => x.state && x.done)
    const vs = earlier.length ? earlier[earlier.length - 1].round : 0
    const previous = earlier.length ? earlier[earlier.length - 1].state : null   // the state of the round this one revises
    // the Dojo loop: the simulated reviewers read the earlier rounds; a later round reuses Round 1's concerns and precedents
    // the server reads the last three rounds, cut to these lengths
    const history = earlier.slice(-3).map(x => ({ round: x.round, reply: x.draft.slice(0, 1500), status: x.state.status, prob: x.state.prob, verdict: String(x.state.verdict ?? x.ac?.verdict ?? '').slice(0, 400), mode: x.state.mode || x.mode || '', reactions: Object.fromEntries(Object.entries(x.state.reactions ?? Object.fromEntries(Object.entries(x.panel || {}).map(([k, v]: any) => [k, v.reaction || '']))).map(([k, v]: any) => [k, String(v).slice(0, 300)])) }))
    up({ vs })
    const first = list0.slice(0, at0).find(x => x.done && x.concerns.length && x.precs.length === x.concerns.length)   // the first round that finished sets the concerns
    const reuse = at0 > 0 && first?.done && first.concerns.length && first.precs.length === first.concerns.length ? { concerns: first.concerns.map((c: any, i: number) => ({ span: c.span, type: c.type, query: c.query, ...(first.checks?.[i]?.severity ? { major: first.checks[i].severity === 'major' } : {}) })), precs: first.precs } : null
    try {
      const resp = await fetch('/api/run', { method: 'POST', signal: ac.signal, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ model: spec, review, draft: dr, manuscript_id: m.manuscript_id, previous, history, reuse, round: at0 + 1, simulator: (retry ? retry.turn.mode : mode) || undefined }) })
      if (!resp.ok) throw new Error((await resp.json().catch(() => ({}))).error || 'HTTP ' + resp.status)
      const rd = resp.body!.getReader(), dec = new TextDecoder(); let buf = ''
      for (;;) {
        const { done, value } = await rd.read(); if (done) break
        buf += dec.decode(value, { stream: true }); let i
        while ((i = buf.indexOf('\n')) >= 0) {
          const line = buf.slice(0, i).trim(); buf = buf.slice(i + 1); if (!line) continue
          const ev = JSON.parse(line)
          if (ev.type === 'start') up({ reused: !!ev.reused, ...(ev.mode ? { mode: ev.mode, modeLabel: modeLabel(modes, ev.mode) } : {}) })
          else if (ev.type === 'concerns') { up({ concerns: ev.concerns, spans: ev.spans, step: 1 }) }
          else if (ev.type === 'precedents') up({ precs: ev.items, lat: ev.latency_ms, step: 2 })
          else if (ev.type === 'evidence') up({ evidence: ev.items, step: 3 })
          else if (ev.type === 'checks') up({ checks: ev.checks, flips: ev.flips || [], coverage: ev.coverage, pointers: ev.pointers || [], parser: ev.parser || '', step: 4 })
          else if (ev.type === 'panel') up({ panel: ev.panel, kind: ev.kind || '' })
          else if (ev.type === 'ac') up({ ac: ev })
          else if (ev.type === 'done') { fin = true; up({ step: 5, done: true, total: ev.timings?.total || 0, state: ev.state || null }) }
          else if (ev.type === 'error') throw new Error(ev.message)
        }
      }
      if (!fin) throw new Error('The run ended early.')
    } catch (e: any) { up({ err: e.name === 'AbortError' ? t('stopped') : t('failed', { e: locMsg(S.lang, e.message || String(e)) }) }) }
    setBusy(false); abort.current = null
  }, [busy, sel, spec, keyed, ownKey, followUp, chat, chats, turns, input, draft, exSel, t, mode, modes])

  const newChat = useCallback(() => { if (busy) abort.current?.abort(); setCur(null); setMs(null); setExSel(null); setMsErr(''); const b = LS.get('rd.box') || {}; setInput(b.input || ''); setDraft(b.draft || ''); if (window.innerWidth < 768) setSide(false); setTimeout(() => taRef.current?.focus(), 50) }, [busy])
  const del = (id: string) => { if (id === cur) newChat(); setChats(cs => cs.filter(c => c.id !== id)) }

  const chatMd = (c: Chat) => `# ${c.title}\n\n` + c.turns.map(x => {
    const L = [(x.followUp ? '' : `## ${t('reviewLabel')}\n\n${x.review}\n\n`) + `## ${t('roundReply', { n: x.round || 1 })}${x.source ? ' (' + t('src_' + x.source) + ')' : ''}\n\n${x.draft}`]
    if (x.checks) L.push(`**${t('diag')}**\n\n` + x.checks.map((c: any) => `- ${x.concerns[c.concern]?.query || c.concern}: ${t('badge' + ({ resolved: 'Answered', partial: 'Partly', unresolved: 'Not' } as any)[c.status])}`).join('\n'))
    if (x.ac?.verdict) L.push(`**${t('verdict')}${x.modeLabel ? ' (' + x.modeLabel + ')' : ''}:** ${x.ac.verdict}`)
    return L.join('\n\n')
  }).join('\n\n---\n\n')
  const slug = (s: string) => s.replace(/[^\w一-鿿-]+/g, '_').slice(0, 40)

  useEffect(() => {
    const h = (e: KeyboardEvent) => {
      const m = e.metaKey || e.ctrlKey, k = e.key.toLowerCase()
      if (m && k === 'k') { e.preventDefault(); setPickOpen(o => !o) }
      else if (m && k === 'b') { e.preventDefault(); setSide(x => !x) }
      else if (m && e.shiftKey && k === 'o') { e.preventDefault(); newChat() }
      else if (m && k === ',') { e.preventDefault(); setSettingsOpen(o => !o) }
    }
    document.addEventListener('keydown', h); return () => document.removeEventListener('keydown', h)
  }, [newChat])

  const onKey = (e: React.KeyboardEvent) => {
    if (e.key !== 'Enter' || e.nativeEvent.isComposing) return
    const mod = e.metaKey || e.ctrlKey
    if (S.sendKey === 'enter' ? !e.shiftKey : mod) { e.preventDefault(); if (canSend) run() }
  }
  const readFile = async (f: File) => { if (!/\.(txt|md|text)$/i.test(f.name) && !f.type.startsWith('text/')) return; const txt = await f.text(); setInput(txt.slice(0, 20000)); taRef.current?.focus() }
  const haveMs = followUp ? !!chat?.ms : !!ms
  const missing = followUp ? (input.trim() ? [] : [t('needDraft')]) : [...(input.trim() ? [] : [t('needReview')]), ...(draft.trim() ? [] : [t('needDraft')]), ...(haveMs ? [] : [t('needPaper')])]
  const canSend = !missing.length && !busy && !msBusy && !unchanged && nextRound <= MAX_ROUND
  const missNote = !busy && missing.length > 0 && (followUp || input || draft || ms) ? <span className="min-w-0 flex-1 text-[0.8125rem] leading-snug text-ink3">{t('missing', { x: missing.join(', ') })}</span>
    : <span className="flex-1" />
  const niceTitle = (s: string) => s && s === s.toUpperCase() && /[A-Z]{3}/.test(s) ? s.toLowerCase().replace(/(^|[\s:(-])([a-z])/g, (_, a, b) => a + b.toUpperCase()).replace(/\b(A|An|The|And|Or|Of|For|In|On|To|With|Can|Via|By|At|As)\b(?!$)/g, (w, _a, i) => i === 0 ? w : w.toLowerCase()) : s
  const msStats = (m: Ms) => [t(m.parser === 'mineru' ? 'parsedMineru' : 'parsedPypdf'), t('msCounts', { n: m.chunks })].join(' · ')
  const msInfo = (m: Ms | null) => m ? <span className="min-w-0 text-[0.8125rem] leading-snug text-ink2"><b className="font-semibold">{niceTitle(m.title || m.name)}</b> · {t(m.parser === 'mineru' ? 'parsedMineru' : 'parsedPypdf')} · {t('msCounts', { n: m.chunks })}{m.anchors && Object.keys(m.anchors).length > 0 ? ' · ' + Object.entries(m.anchors).filter(([k]) => ['table', 'figure', 'section'].includes(k)).map(([k, v]) => { const one = 'anc_' + k + '1'; return v === 1 && tr(S.lang, one) !== one ? t(one, { n: v }) : t('anc_' + k, { n: v }) }).join(', ') : ''}</span> : null
  // revision helpers under the editor: the authors' real reply as a sample next round, and going back to the last round's reply
  const ex = chat?.ex
  const reviseChips = followUp && !busy ? <div className="flex shrink-0 flex-wrap items-center gap-2 px-1 pt-2">
    {ex?.revision && input.trim() !== ex.revision.trim() && !turns.some(x => x.draft.trim() === ex.revision!.trim()) && <button className="chip" onClick={() => { setInput(ex.revision!); setTimeout(() => taRef.current?.focus(), 30) }}><Icon n="draft" s={14} />{t('trySample', { n: nextRound })}</button>}
    {unchanged && <span className="text-[0.8125rem] text-ink3">{t('editToRun', { n: nextRound })}</span>}
    {latest && !unchanged && <button className="linkbtn text-[0.8125rem]" onClick={() => setInput(latest.draft)}>{t('resetTo', { n: turns.length })}</button>}
  </div> : null
  const pdfInput = <input ref={pdfRef} type="file" accept="application/pdf,.pdf" hidden onChange={e => { const f = e.target.files?.[0]; if (f) uploadPdf(f); e.target.value = '' }} />
  const pdfPicker = ms && !msBusy ? <div className="paper-row">{pdfInput}
    <Icon n="book" s={18} className="shrink-0 text-ink3" />
    <div className="min-w-0 flex-1"><div className="truncate text-[0.8125rem] font-semibold" title={ms.title || ms.name}>{niceTitle(ms.title || ms.name)}</div><div className="truncate text-[0.75rem] text-ink3">{msStats(ms)}</div>{msErr && <div className="text-[0.75rem] text-err">{msErr}</div>}</div>
    <button className="chip shrink-0 !px-3 !py-1 !text-[0.75rem]" onClick={() => pdfRef.current?.click()}>{t('msRemove')}</button>
  </div> : <div className="flex min-w-0 flex-wrap items-center gap-2">{pdfInput}
    <button className="chip" disabled={msBusy} onClick={() => pdfRef.current?.click()}>{msBusy ? <span className="spin" /> : <Icon n="plus" s={15} />}{msBusy ? t('parsing') : t('paperPdf')}</button>
    {msErr && <span className="text-[0.8125rem] text-err">{msErr}</span>}
  </div>
  const q = query.trim().toLowerCase()
  const groups = useMemo(() => {
    const g: Record<string, Chat[]> = {}; [...chats].sort((a, b) => b.ts - a.ts).filter(c => !q || c.title.toLowerCase().includes(q) || c.turns[0]?.review.toLowerCase().includes(q)).forEach(c => (g[groupOf(c.ts)] = g[groupOf(c.ts)] || []).push(c))
    return ['today', 'yesterday', 'prev7', 'older'].filter(k => g[k]).map(k => [k, g[k]] as const)
  }, [chats, q])

  const sendBtn = busy
    ? <button className="pri size-10" aria-label={t('stop')} onClick={() => abort.current?.abort()}><Icon n="stop" s={16} /></button>
    : <button className="pri run-btn" disabled={!canSend} title={!busy && unchanged ? t('editToRun', { n: nextRound }) : undefined} onClick={() => run()}>{t('runRound', { n: nextRound })}</button>
  const modelBtn = <>
    {keyed && <button className={`chip ${phone ? 'key-ic !px-2.5' : ''}`} aria-label={t('apiKey')} onClick={() => setKeyOpen(true)}>{phone && <Icon n="shield" s={16} />}<span className={`size-1.5 shrink-0 rounded-full ${ownKey ? 'bg-rz' : 'ring-[1.5px] ring-ink3 ring-inset'}`} />{!phone && t('apiKey')}</button>}
    <ModePicker modes={modes} value={mode} onChange={pickMode} open={modeOpen} setOpen={setModeOpen} />
    <ModelPicker status={status} sel={sel} setSel={setSel} open={pickOpen} setOpen={o => { setPickOpen(o); if (!o) setPickConnect(false) }} openConnect={pickConnect} />
  </>
  // wide empty state: the review and the draft side by side, the same places they keep after sending
  const pair = (
    <Lens className="composer rise w-full !rounded-[1.75rem] p-3" bezel={28} blur={16}>
      <div className="pair">
        <label><span className="lbl">{t('reviewLabel')}</span><textarea ref={taRef} autoFocus className="fld scroll" value={input} onChange={e => setInput(e.target.value)} onKeyDown={onKey} placeholder={t('phReview')} spellCheck={false} /></label>
        <label><span className="lbl">{t('draftReply')}</span><textarea className="fld scroll" value={draft} onChange={e => setDraft(e.target.value)} onKeyDown={onKey} placeholder={t('draftPh')} spellCheck={false} /></label>
      </div>
      <div className="mt-2 border-t border-line pt-2">{pdfPicker}</div>
      <div className="mt-2 flex items-center justify-end gap-2">{missNote}{modelBtn}{sendBtn}</div>
    </Lens>
  )
  const readerMs: any = followUp ? chat?.ms || null : ms
  useEffect(() => {
    const f = (e: Event) => { const g = (e as CustomEvent).detail; if (!three && !g.again) { setReaderOpen(true); setTimeout(() => gotoPaper({ ...g, again: true }), 250) } }
    window.addEventListener('rd-goto', f); return () => window.removeEventListener('rd-goto', f)
  }, [three])
  const readerSrc: string | null = readerMs ? (readerMs.manuscript_id.startsWith('sample:') ? '/api/sample_pdf/' + encodeURIComponent(readerMs.manuscript_id.slice(7)) : pdfUrls.current[readerMs.manuscript_id] || null) : null
  const readerNode = <PdfReader ms={readerMs} src={readerSrc} busy={msBusy} onPick={() => pdfRef.current?.click()} />
  const editor = shown && (
    <Lens className="composer split-editor !rounded-[1.5rem] p-3" bezel={22} blur={16}>
      <div className="h px-2 pt-1">{t('replyForRound', { n: nextRound })}</div>
      {chat?.ms && <div className="truncate px-2 pb-1.5 text-[0.75rem] text-ink3" title={chat.ms.title || chat.ms.name}>{t('msUsed')}: {chat.ms.title || chat.ms.name} · {t(chat.ms.parser === 'mineru' ? 'parsedMineru' : 'parsedPypdf')} · {t('msCounts', { n: chat.ms.chunks })}</div>}
      <textarea ref={taRef} className="fld scroll min-h-0 flex-1" value={input} onChange={e => setInput(e.target.value)} onKeyDown={onKey} placeholder={t('draftPh')} spellCheck={false} aria-label={t('replyForRound', { n: nextRound })} />
      {reviseChips}
      <div className="mt-1.5 flex flex-wrap items-center gap-2">{missNote}{modelBtn}<span className="ml-auto">{sendBtn}</span></div>
    </Lens>
  )
  const compact = followUp && (phone || !wide)
  const composer = (
    <Lens className="composer rise w-full !rounded-[1.75rem] p-3" bezel={28} blur={16}>
      <div className="flex items-end gap-2"><AutoTA tref={taRef} maxH={followUp && !taFocus ? (compact ? 2.4 : 4.5) : phone ? 9 : 19} onFocus={() => { setTaFocus(true); if (compact) setDockPin(true) }} onBlur={() => setTaFocus(false)} autoFocus={!followUp && !phone} className="fld" rows={followUp ? 1 : 3} value={input} onChange={e => setInput(e.target.value)} onKeyDown={onKey}
        placeholder={followUp ? t('phFollow') : t('phReview')} spellCheck={false} aria-label={followUp ? t('replyForRound', { n: nextRound }) : t('reviewLabel')} />
      {compact && !dockPin && sendBtn}</div>
      {followUp && (!compact || dockPin) && reviseChips}
      {!followUp && <div className="rise mt-2 border-t border-line pt-2">
        <div className="lbl mb-1 px-2">{t('draftReply')}</div>
        <AutoTA maxH={13} className="fld" rows={2} value={draft} onChange={e => setDraft(e.target.value)} onKeyDown={onKey} placeholder={t('draftPh')} spellCheck={false} />
      </div>}
      {(!compact || dockPin) && <div className={`mt-1.5 flex flex-wrap items-center gap-2 ${phone ? 'ctl-dock' : ''}`}>
        {!followUp ? pdfPicker : chat?.ms && <div className="hidden min-w-0 sm:block">{msInfo(chat.ms)}</div>}
        {missNote}
        {modelBtn}
        {compact && <button className="linkbtn shrink-0 px-1 text-[0.8125rem]" onClick={() => setDockPin(false)}>{t('less')}</button>}
        {sendBtn}
      </div>}
    </Lens>
  )
  // start screen below the two-pane width: review, draft and paper as separate cards, then the controls (a sticky bar on phones)
  const exChips = cfg?.examples?.length > 0 ? <div className={phone ? 'ex-strip' : 'mt-5 flex flex-wrap justify-center gap-2'}>{cfg.examples.map((e: any) => (
    <button key={e.name} className={`chip ${exSel?.name === e.name ? 'on' : ''}`} title={e.title} onClick={() => { setInput(e.review); setDraft(e.draft || ''); setExSel(e); setRevOpen(false); setDraftOpen2(false); if (e.ms) useSample(e.ms) }}>
      {e.venue ? <span className="text-ink3">{e.venue}</span> : null}{t('ex:' + e.name) === 'ex:' + e.name ? e.name : t('ex:' + e.name)}</button>))}</div> : null
  const fold = (open: boolean, set: (b: boolean) => void, v: string, lim: number) => v.length > lim ? <button className="linkbtn text-[0.75rem]" onClick={() => set(!open)}>{open ? t('less') : t('expand')}{chev(open, 12)}</button> : null
  const startCards = (
    <div className="start-cards">
      <Lens className="composer rise w-full !rounded-[1.25rem] p-3" bezel={22} blur={16}>
        <div className="card-head"><span className="lbl">{t('reviewLabel')}</span>{fold(revOpen, setRevOpen, input, phone ? 260 : 420)}</div>
        <AutoTA tref={taRef} maxH={revOpen ? 40 : phone ? 7 : 12} autoFocus={!phone} className={`fld ${!revOpen && input.length > (phone ? 260 : 420) ? "fld-fade" : ""}`} rows={3} value={input} onChange={e => setInput(e.target.value)} onKeyDown={onKey} placeholder={t('phReview')} spellCheck={false} aria-label={t('reviewLabel')} />
      </Lens>
      <Lens className="composer rise w-full !rounded-[1.25rem] p-3" bezel={22} blur={16}>
        <div className="card-head"><span className="lbl">{t('draftReply')}</span>{fold(draftOpen2, setDraftOpen2, draft, phone ? 200 : 360)}</div>
        <AutoTA maxH={draftOpen2 ? 40 : phone ? 6 : 10} className={`fld ${!draftOpen2 && draft.length > (phone ? 200 : 360) ? "fld-fade" : ""}`} rows={2} value={draft} onChange={e => setDraft(e.target.value)} onKeyDown={onKey} placeholder={t('draftPh')} spellCheck={false} aria-label={t('draftReply')} />
      </Lens>
      <Lens className="composer rise w-full !rounded-[1.25rem] px-3 py-2.5" bezel={22} blur={16}>{pdfPicker}</Lens>
      <div className="ctl-bar">{missNote}{modelBtn}{sendBtn}</div>
    </div>
  )

  return (
    <Ctx.Provider value={ctx}>
      <div className="flex h-full" style={{ ['--cw' as any]: WIDTH[S.width] }}
        onDragOver={e => { if (e.dataTransfer.types.includes('Files')) { e.preventDefault(); setDrag(true) } }} onDragLeave={e => { if (e.currentTarget === e.target) setDrag(false) }}
        onDrop={e => { e.preventDefault(); setDrag(false); const f = e.dataTransfer.files?.[0]; if (!f) return; if (/\.pdf$/i.test(f.name) || f.type === 'application/pdf') uploadPdf(f); else if (/\.(txt|md|text)$/i.test(f.name) || f.type.startsWith('text/')) readFile(f); else setMsErr(t('pdfOnly')) }}>
        <div className="aurora" aria-hidden><i /><i /><i /><i /><i /><i /><i /></div>
        <div className="scrim" data-open={side} onClick={() => setSide(false)} />
        <aside className="side" data-open={side} inert={!side}>
          <div className="in glass">
            <div className="flex items-center gap-2.5 px-3.5 pt-3.5 pb-2">
              <Logo s={32} />
              <span className="flex-1 text-[1.0625rem] font-bold tracking-tight">LocRebut</span>
              <button className="hv grid size-9 place-items-center" aria-label={t('closeSide')} onClick={() => setSide(false)}><Icon n="sidebar" s={18} /></button>
            </div>
            <div className="px-2.5 pt-1"><button className="chip w-full !justify-center !py-2.5 !text-[0.875rem] !font-semibold" onClick={newChat}><Icon n="plus" s={16} />{t('newChat')}</button></div>
            {chats.length > 4 && <div className="relative mx-2.5 mt-2.5"><Icon n="search" s={15} className="pointer-events-none absolute top-1/2 left-3 z-10 -translate-y-1/2 text-ink3" /><input className="txt !rounded-full !py-1.5 !pl-9 !text-[0.8125rem]" placeholder={t('searchChats')} value={query} onChange={e => setQuery(e.target.value)} /></div>}
            <nav className="scroll mt-1 min-h-0 flex-1 overflow-y-auto px-2.5 pb-2" aria-label={t('chatHistory')}>
              {groups.map(([g, list]) => <div key={g}>
                <div className="lbl px-3 pt-4 pb-1.5">{t(g)}</div>
                {list.map(c => (
                  <div key={c.id} className={`row-m group ${c.id === cur ? 'on' : ''}`} title={c.title} onClick={() => { if (busy) abort.current?.abort(); setCur(c.id); setPick(null); setInput(''); if (window.innerWidth < 1100) setSide(false) }} onDoubleClick={() => setRenaming(c.id)}>
                    {renaming === c.id
                      ? <input autoFocus className="txt !py-0.5 !text-[0.8125rem]" defaultValue={c.title} onClick={e => e.stopPropagation()} onBlur={e => { setChats(cs => cs.map(x => x.id === c.id ? { ...x, title: e.target.value.trim() || x.title, named: true } : x)); setRenaming(null) }} onKeyDown={e => { if (e.key === 'Enter') (e.target as HTMLInputElement).blur(); if (e.key === 'Escape') setRenaming(null) }} />
                      : <><span className="min-w-0 flex-1 truncate">{c.title}</span>
                          <RowMenu t={t} onRename={() => setRenaming(c.id)} onDelete={() => del(c.id)} /></>}
                  </div>))}
              </div>)}
              {chats.length > 0 && q && !groups.length && <p className="px-3 pt-4 text-[0.8125rem]">{t('noChats')}</p>}
            </nav>
            <div className="border-t border-line p-2.5"><button className="row-m" onClick={() => setSettingsOpen(true)}><Icon n="settings" s={18} />{t('settings')}</button></div>
          </div>
        </aside>

        <main ref={mainRef} className="relative z-[1] flex min-w-0 flex-1 flex-col">
          {phone ? <div className="mbar">
            <button className="hv grid size-9 place-items-center rounded-full" aria-label={t('openSide')} onClick={() => setSide(true)}><Icon n="sidebar" s={18} /></button>
            <button className="hv grid size-9 place-items-center rounded-full" aria-label={t('newChat')} onClick={newChat}><Icon n="new-chat" s={18} /></button>
            <div className="min-w-0 flex-1 truncate px-1 text-center text-[0.9375rem] font-semibold">{chat ? chat.title : 'LocRebut'}</div>
            {chat ? <button className="hv grid size-9 place-items-center rounded-full" aria-label={t('exportChat')} onClick={() => { download(slug(chat.title) + '.md', chatMd(chat), 'text/markdown'); setToast('✓ ' + t('exportChat')) }}><Icon n="download" s={17} /></button> : <span className="size-9" />}
          </div> :
          <div className="pointer-events-none absolute top-2.5 right-3 left-3 z-20 flex h-11 items-center gap-2">
            {!side && <Lens className="pointer-events-auto flex items-center gap-0.5 !rounded-full p-1" blur={5} bezel={16}>
              <button className="hv grid size-9 place-items-center" aria-label={t('openSide')} onClick={() => setSide(true)}><Icon n="sidebar" s={18} /></button>
              <button className="hv grid size-9 place-items-center" aria-label={t('newChat')} onClick={newChat}><Icon n="new-chat" s={18} /></button>
            </Lens>}
            {chat && !side && <Lens className="pointer-events-auto max-w-[60%] !rounded-full px-4 py-2 text-[0.875rem] font-semibold" blur={5} bezel={16}><div className="truncate">{chat.title}</div></Lens>}
            <span className="flex-1" />
            {!three && readerMs && <button className="glass pointer-events-auto flex h-10 items-center gap-2 !rounded-full px-4 text-[0.875rem] font-semibold" onClick={() => setReaderOpen(o => !o)}><Icon n="book" s={16} />{t('readerOpen')}</button>}
            {chat && <button className="glass pointer-events-auto grid size-10 place-items-center !rounded-full" aria-label={t('exportChat')} title={t('exportChat')} onClick={() => { download(slug(chat.title) + '.md', chatMd(chat), 'text/markdown'); setToast('✓ ' + t('exportChat')) }}><Icon n="download" s={17} /></button>}
          </div>}

          {!followUp ? (
            <div className="start-scroll scroll flex flex-1 flex-col items-center justify-center overflow-y-auto px-4 pb-10">
              <div className="w-full" style={{ maxWidth: wide && three ? 'min(100rem, 100%)' : wide ? 'min(70rem, 100%)' : 'min(var(--cw), 100%)' }}>
                <h1 className="mt-0 mb-7 text-center text-[clamp(1.75rem,3vw,2.25rem)] leading-tight font-semibold tracking-tight text-balance">{t('greeting')}</h1>
                {phone && exChips}
                {wide && three ? <div className="start-3">{pair}<div className="reader-col">{readerNode}</div></div> : wide ? pair : startCards}
                {!phone && cfg?.examples?.length > 0 && <div className="mt-5 flex flex-wrap justify-center gap-2">{cfg.examples.map((e: any) => (
                  <button key={e.name} className={`chip ${exSel?.name === e.name ? 'on' : ''}`} title={e.title} onClick={() => { setInput(e.review); setDraft(e.draft || ''); setExSel(e); if (e.ms) useSample(e.ms); setTimeout(() => { document.querySelectorAll('.pair textarea').forEach(x => { x.scrollTop = 0 }); taRef.current?.focus({ preventScroll: true }); if (taRef.current) taRef.current.scrollTop = 0 }, 30) }}>{e.venue ? <span className="text-ink3">{e.venue}</span> : null}{t('ex:' + e.name) === 'ex:' + e.name ? e.name : t('ex:' + e.name)}</button>))}</div>}
              </div>
            </div>
          ) : wide && shown ? (
            <div className="split-wrap">
              <div key={shown.id} className="contents"><TurnView split reader={three ? readerNode : undefined} t={shown} editor={editor} onRetry={() => run({ cid: chat!.id, turn: shown })} onFixKey={fixKey}
                top={<>
                  {latest && shown.id !== latest.id && <div className="glass-strong flex items-center gap-3 !rounded-full px-4 py-2 text-[0.8125rem]"><span className="flex-1">{t('viewingRound', { n: shown.round || turns.indexOf(shown) + 1 })}</span><button className="linkbtn" onClick={() => setPick(null)}>{t('jumpLatest')}</button></div>}
                  <Rounds turns={turns} shown={shown.id} onPick={id => setPick(id === latest?.id ? null : id)} />
                </>} /></div>
            </div>
          ) : (
            <>
              <div ref={scroller} onScroll={e => { const el = e.currentTarget; setFar(el.scrollHeight - el.scrollTop - el.clientHeight > 500) }} className="scroll flex-1 overflow-y-auto px-4 pt-[4.5rem]" style={{ paddingBottom: dock + 16 }}>
                <div className="mx-auto space-y-10" style={{ maxWidth: 'var(--cw)' }}>
                  {turns.map(x => <div key={x.id} id={'turn-' + x.id} style={{ scrollMarginTop: 72 }}><TurnView t={x} onRetry={() => run({ cid: chat!.id, turn: x })} onFixKey={fixKey} onEdit={() => { setInput(x.draft); setTimeout(() => taRef.current?.focus(), 30) }}
                    top={x.id === latest?.id ? <Rounds turns={turns} shown={x.id} onPick={id => document.getElementById('turn-' + id)?.scrollIntoView({ block: 'start', behavior: 'smooth' })} /> : null} /></div>)}
                </div>
              </div>
              <div ref={dockRef} className="dock pointer-events-none absolute right-0 bottom-0 left-0 z-10 px-4 [&>*]:pointer-events-auto" style={{ paddingBottom: 'calc(.625rem + env(safe-area-inset-bottom))' }}>
                {far && <button className="chip pointer-events-auto max-sm:!hidden !bg-(--g-strong) !absolute -top-11 left-1/2 -translate-x-1/2" onClick={() => scroller.current?.scrollTo({ top: scroller.current.scrollHeight, behavior: 'smooth' })}><Icon n="chevron-down" s={14} />{t('scrollDown')}</button>}
                <div className="mx-auto" style={{ maxWidth: 'var(--cw)' }}>{composer}</div>
              </div>
            </>
          )}
          {!three && readerOpen && <PdfReader drawer ms={readerMs} src={readerSrc} busy={msBusy} onPick={() => pdfRef.current?.click()} onClose={() => setReaderOpen(false)} />}
          {drag && <div className="fade-in pointer-events-none absolute inset-3 z-30 grid place-items-center rounded-[1.5rem] border-2 border-dashed border-acc bg-accsoft text-[1rem] text-acc">.txt / .md</div>}
        </main>

        {settingsOpen && <SettingsModal nChats={chats.length} onClose={() => setSettingsOpen(false)}
          onExport={() => download('locrebut-chats.json', JSON.stringify(chats, null, 1), 'application/json')}
          onExportMd={() => download('locrebut-chats.md', chats.map(chatMd).join('\n\n\n'), 'text/markdown')}
          onClearChats={() => { newChat(); setChats([]); LS.set('rd.chats', []) }}
          onClearKey={() => { saveKey('', false); setOwnKey(''); localStorage.removeItem('rd.key'); const e = LS.get('rd.ep'); if (e) LS.set('rd.ep', { ...e, remember: false }); setToast('✓') }} />}
        {keyOpen && <KeyModal value={ownKey} onSave={setOwnKey} onClose={() => setKeyOpen(false)} />}
        {toast && <div className="toast glass-strong px-4 py-2 text-[0.875rem] font-medium" role="status">{toast}</div>}
      </div>
    </Ctx.Provider>
  )
}
