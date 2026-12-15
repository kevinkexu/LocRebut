import { PopoverTrigger } from '@ui-sdk/react/popover'
import { GlassPopover, GlassPopoverContent } from './components/liquid-glass/glass-popover'
import { Sheet, useNarrow } from './Sheet'
import { useI } from './i18n'
import { Icon } from './ui'

// The judge of the last step: the server lists the modes best first, the default marked. No scores are shown here.
export type Mode = { name: string; label: string; doc: string; tag?: string; default?: boolean }

export const modeLabel = (modes: Mode[] | undefined, name: string | undefined) => (modes || []).find(m => m.name === name)?.label || name || ''

export function ModePicker({ modes, value, onChange, open, setOpen }: { modes: Mode[]; value: string; onChange: (n: string) => void; open: boolean; setOpen: (o: boolean) => void }) {
  const narrow = useNarrow()
  const { t } = useI()
  if (!modes || modes.length < 2) return null
  const cur = modes.find(m => m.name === value) || modes.find(m => m.default) || modes[0]
  const body = <>
        <div className="text-ink">
          <div className="border-b border-line px-4 py-3"><div className="text-[0.9375rem] font-semibold">{t('judgeMode')}</div><div className="mt-0.5 text-[0.75rem] text-ink3">{t('judgeModeSub')}</div></div>
          <div className="scroll max-h-[min(28rem,calc(100vh-12rem))] overflow-y-auto p-2" role="listbox" aria-label={t('judgeMode')}>
            {modes.map(m => {
              const on = m.name === cur.name
              return <button key={m.name} role="option" aria-selected={on} className={`row-m mode-row !items-start ${on ? 'cur' : ''}`} onClick={() => { onChange(m.name); setOpen(false) }}>
                <span className="min-w-0 flex-1 text-left">
                  <span className="flex flex-wrap items-center gap-1.5"><span className="font-semibold">{m.label}</span>{m.default && <span className="pill r !py-0 !text-[0.6875rem]">{t('modeDefault')}</span>}{m.tag && <span className="pill !py-0 !text-[0.6875rem]">{t('tag_' + m.tag) === 'tag_' + m.tag ? m.tag : t('tag_' + m.tag)}</span>}</span>
                  <span className="mt-0.5 block text-[0.75rem] leading-snug text-ink2">{t('mdoc_' + m.name) === 'mdoc_' + m.name ? m.doc : t('mdoc_' + m.name)}</span>
                </span>
                <span className={`mt-0.5 w-4 shrink-0 text-acc ${on ? '' : 'invisible'}`}><Icon n="check" s={15} /></span>
              </button>
            })}
          </div>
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
      <GlassPopoverContent className="w-[min(25rem,calc(100vw-1.5rem))] glass-strong p-0" over="edge" side="top" align="end" sideOffset={10}>{body}</GlassPopoverContent>
    </GlassPopover>
    )
  )
}
