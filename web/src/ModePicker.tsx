import { useEffect, useState } from 'react'
import { PopoverTrigger } from '@ui-sdk/react/popover'
import { GlassPopover, GlassPopoverContent } from './components/liquid-glass/glass-popover'
import { Sheet, useNarrow } from './Sheet'
import { useI } from './i18n'
import { Icon } from './ui'

// The judge of the last step: the server lists the modes best first, the default marked. No scores are shown here.
export type Mode = { name: string; label: string; doc: string; tag?: string; default?: boolean }

export const modeLabel = (modes: Mode[] | undefined, name: string | undefined) => (modes || []).find(m => m.name === name)?.label || name || ''

// Two groups, as the menu shows them: a judge or an area chair decides directly, or a simulated reviewer rewrites the review first.
const SIM = new Set(['agentreview', 'liang'])
export const modeGroup = (name?: string) => (name && SIM.has(name) ? 'sim' : 'direct')

const P: Record<string, string[]> = {
  outcome_judge: ['M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z', 'm9 12 2 2 4-4'],
  whole_paper: ['m16 16 3-8 3 8c-.87.65-1.92 1-3 1s-2.13-.35-3-1Z', 'm2 16 3-8 3 8c-.87.65-1.92 1-3 1s-2.13-.35-3-1Z', 'M7 21h10M12 3v18M3 7h2c2 0 5-1 7-2 2 1 5 2 7 2h2'],
  calibrated_panel: ['M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2', 'M9 3a4 4 0 1 0 0 8 4 4 0 0 0 0-8', 'M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75'],
  agentreview: ['M11.5 15H7a4 4 0 0 0-4 4v2', 'M21.38 16.62a1 1 0 0 0-3-3l-4 4.01a2 2 0 0 0-.51.85l-.84 2.87a.5.5 0 0 0 .62.62l2.87-.84a2 2 0 0 0 .85-.5z', 'M10 3a4 4 0 1 0 0 8 4 4 0 0 0 0-8'],
  liang: ['M12.5 22H18a2 2 0 0 0 2-2V7l-5-5H6a2 2 0 0 0-2 2v9.5', 'M14 2v4a2 2 0 0 0 2 2h4', 'M13.38 15.62a1 1 0 0 0-3-3L5.37 17.63a2 2 0 0 0-.51.85l-.84 2.87a.5.5 0 0 0 .62.62l2.87-.84a2 2 0 0 0 .85-.5z'],
}
export const ModeIcon = ({ name, s = 16 }: { name: string; s?: number }) => <svg aria-hidden width={s} height={s} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" className="shrink-0">{(P[name] || P.whole_paper).map((d, i) => <path key={i} d={d} />)}</svg>

export function ModePicker({ modes, value, onChange, open, setOpen }: { modes: Mode[]; value: string; onChange: (n: string) => void; open: boolean; setOpen: (o: boolean) => void }) {
  const narrow = useNarrow()
  const { t } = useI()
  const [cmp, setCmp] = useState(false)
  useEffect(() => { if (!open) setCmp(false) }, [open])
  if (!modes || modes.length < 2) return null
  const cur = modes.find(m => m.name === value) || modes.find(m => m.default) || modes[0]
  const has = (k: string) => t(k) !== k
  const CHK = new Set(['outcome_judge', 'calibrated_panel'])
  const row = (m: Mode) => {
    const on = m.name === cur.name
    return <button key={m.name} role="option" aria-selected={on} className={`mode-row ${on ? 'on' : ''}`} onClick={() => { onChange(m.name); setOpen(false) }}>
      <span className="mode-ic"><ModeIcon name={m.name} s={16} /></span>
      <span className="min-w-0 flex-1">
        <span className="flex flex-wrap items-center gap-x-1.5 gap-y-0.5"><span className="font-semibold">{m.label}</span>{m.default && <span className="mode-def">{t('modeDefault')}</span>}</span>
        <span className="mt-0.5 flex flex-wrap items-center gap-x-1.5 gap-y-0.5 text-[0.75rem] leading-snug text-ink2">{has('ml_' + m.name) ? t('ml_' + m.name) : m.doc}{CHK.has(m.name) && <span className="mode-chk">{t('chipChecks')}</span>}</span>
      </span>
      <span className={`w-4 shrink-0 text-acc ${on ? '' : 'invisible'}`}><Icon n="check" s={15} /></span>
    </button>
  }
  const groups = (['direct', 'sim'] as const).map(g => ({ g, ms: modes.filter(m => modeGroup(m.name) === g) })).filter(x => x.ms.length)
  const known = modes.filter(m => has('tw_' + m.name))
  const table = <div className="px-3 pb-3 pt-2">
    <button className="linkbtn mb-2 inline-flex items-center gap-1 text-[0.8125rem]" onClick={() => setCmp(false)}><Icon n="chevron-down" s={14} style={{ transform: 'rotate(90deg)' }} />{t('cmpBack')}</button>
    <table className="mode-cmp"><thead><tr><th>{t('cmpMethod')}</th><th>{t('f_who')}</th><th>{t('f_reads')}</th><th>{t('f_gives')}</th></tr></thead>
      <tbody>{known.map(m => <tr key={m.name}><td>{m.label}</td><td>{t('tw_' + m.name)}</td><td>{t('tr_' + m.name)}</td><td>{t('tg_' + m.name)}</td></tr>)}</tbody></table>
  </div>
  const body = <>
        <div className="text-ink">
          <div className="border-b border-line px-4 py-3"><div className="text-[0.9375rem] font-semibold">{t('judgeMode')}</div></div>
          {cmp ? table : <div className="scroll max-h-[min(36rem,calc(100vh-10rem))] overflow-y-auto px-2 pb-2" role="listbox" aria-label={t('judgeMode')}>
            {groups.map(({ g, ms }) => <div key={g} className="pt-2.5">
              <div className="px-2.5 pb-1 text-[0.71875rem] font-semibold text-ink3">{t('grp_' + g)}</div>
              <div className="flex flex-col gap-0.5">{ms.map(row)}</div>
            </div>)}
            {known.length > 1 && <div className="mx-1 mt-2 border-t border-line px-1.5 pt-2.5"><button className="linkbtn inline-flex items-center gap-1 text-[0.8125rem]" onClick={() => setCmp(true)}><svg aria-hidden width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><circle cx="12" cy="12" r="9.5" /><path d="M12 16.5v-5M12 8h.01" /></svg>{t('cmpLink')}</button></div>}
          </div>}
        </div>
      </>
  return (
    narrow ? <>
      <button type="button" className="chip" aria-label={t('judgeMode')} aria-expanded={open} onClick={() => setOpen(!open)}>
        <span className="mode-pre hidden text-ink3 sm:inline">{t('judgeBy')}:</span>
        <span className="max-w-[min(12rem,34vw)] truncate">{cur.label}</span><Icon n="chevron-down" s={14} style={{ transform: open ? 'rotate(180deg)' : 'none', transition: 'transform .2s' }} />
      </button>
      <Sheet open={open} onClose={() => setOpen(false)} label={t('judgeMode')}><div className="sheet-body">{body}</div></Sheet>
    </> : (
    <GlassPopover open={open} onOpenChange={setOpen}>
      <PopoverTrigger className="chip" aria-label={t('judgeMode')}>
        <span className="mode-pre hidden text-ink3 sm:inline">{t('judgeBy')}:</span>
        <span className="max-w-[min(12rem,34vw)] truncate">{cur.label}</span><Icon n="chevron-down" s={14} style={{ transform: open ? 'rotate(180deg)' : 'none', transition: 'transform .2s' }} />
      </PopoverTrigger>
      <GlassPopoverContent className="w-[min(27rem,calc(100vw-1.5rem))] glass-strong p-0" over="edge" side="top" align="end" sideOffset={10}>{body}</GlassPopoverContent>
    </GlassPopover>
    )
  )
}
