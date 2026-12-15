import { useEffect, useState } from 'react'
import type React from 'react'
import { createPortal } from 'react-dom'

// Phones: menus open as a bottom sheet over a dimmed page instead of a popover next to the button.
export function useNarrow() {
  const [n, setN] = useState(() => typeof window !== 'undefined' && window.innerWidth < 768)
  useEffect(() => { const mq = window.matchMedia('(max-width: 767px)'); const f = () => setN(mq.matches); mq.addEventListener('change', f); return () => mq.removeEventListener('change', f) }, [])
  return n
}

export function Sheet({ open, onClose, label, children }: { open: boolean; onClose: () => void; label: string; children: React.ReactNode }) {
  useEffect(() => {
    if (!open) return
    const h = (e: KeyboardEvent) => { if (e.key === 'Escape') { onClose(); (document.activeElement as HTMLElement | null)?.blur() } }
    window.addEventListener('keydown', h); const o = document.body.style.overflow; document.body.style.overflow = 'hidden'; document.body.classList.add('sheet-open')
    // keep the sheet above the on-screen keyboard: the visual viewport shrinks when it opens
    const vv = window.visualViewport, kb = () => { if (vv) document.documentElement.style.setProperty('--kb', Math.max(0, window.innerHeight - vv.height - vv.offsetTop) + 'px') }
    kb(); vv?.addEventListener('resize', kb); vv?.addEventListener('scroll', kb)
    return () => { window.removeEventListener('keydown', h); document.body.style.overflow = o; document.body.classList.remove('sheet-open'); vv?.removeEventListener('resize', kb); vv?.removeEventListener('scroll', kb); document.documentElement.style.setProperty('--kb', '0px') }
  }, [open])
  if (!open) return null
  return createPortal(
    <div className="sheet-wrap" onClick={() => { onClose(); (document.activeElement as HTMLElement | null)?.blur() }}>
      <div className="sheet" role="dialog" aria-modal="true" aria-label={label} onClick={e => e.stopPropagation()}>
        <div className="sheet-top"><span className="sheet-handle" /></div>
        {children}
      </div>
    </div>, document.body)
}
