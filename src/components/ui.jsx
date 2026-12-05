import { createContext, useContext, useEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import qrcode from 'qrcode-generator'
import { Check, Copy, X } from 'lucide-react'
import { useT } from '../i18n'

// ---- view context: lets the same flow render as website or Telegram Mini App ----
export const ViewContext = createContext({ mode: 'web', mainSlot: null })
export const useView = () => useContext(ViewContext)

export function Logo({ size = 36, withText = true, sub = true }) {
  return (
    <div className="flex items-center gap-2.5">
      <svg width={size} height={size} viewBox="0 0 40 40" aria-hidden>
        <defs>
          <linearGradient id="lg" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="#84CC16" />
            <stop offset="1" stopColor="#4D7C0F" />
          </linearGradient>
        </defs>
        <circle cx="20" cy="20" r="20" fill="url(#lg)" />
        <path d="M20 30s-9-5.6-9-12a5 5 0 0 1 9-3 5 5 0 0 1 9 3c0 6.4-9 12-9 12z" fill="#fff" />
        <path d="M20 26c0-4 2-7 5-8.5" stroke="#65A30D" strokeWidth="1.8" fill="none" strokeLinecap="round" />
      </svg>
      {withText && (
        <div className="leading-tight">
          <div className="font-extrabold tracking-tight text-slate-900" style={{ fontSize: size * 0.48 }}>БЛАГООБМЕН</div>
          {sub && <div className="text-[11px] font-medium text-sky-700/80">blago.cx</div>}
        </div>
      )}
    </div>
  )
}

export function CurrencyIcon({ c, size = 32 }) {
  const small = c.glyph.length > 1
  return (
    <div
      className="shrink-0 rounded-full grid place-items-center font-bold shadow-sm ring-2 ring-white"
      style={{ width: size, height: size, background: c.color, color: c.fg || '#fff', fontSize: small ? size * 0.3 : size * 0.48 }}
    >
      {c.glyph}
    </div>
  )
}

export function CopyButton({ value, compact = false, className = '' }) {
  const { t } = useT()
  const [done, setDone] = useState(false)
  const onCopy = async () => {
    try { await navigator.clipboard.writeText(value) } catch {
      const ta = document.createElement('textarea'); ta.value = value; document.body.appendChild(ta); ta.select()
      try { document.execCommand('copy') } catch { /* ignore */ }
      ta.remove()
    }
    setDone(true); setTimeout(() => setDone(false), 1500)
  }
  return (
    <button type="button" onClick={onCopy}
      className={`inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-semibold transition ${done ? 'bg-leaf-soft text-leaf-deep' : 'bg-sky-soft text-sky-800 hover:bg-sky-200'} ${className}`}>
      {done ? <Check size={14} /> : <Copy size={14} />}
      {!compact && (done ? t('copied') : t('copy'))}
    </button>
  )
}

export function QRCode({ value, size = 168 }) {
  const path = useMemo(() => {
    const qr = qrcode(0, 'M')
    qr.addData(value)
    qr.make()
    const n = qr.getModuleCount()
    let d = ''
    for (let r = 0; r < n; r++) for (let c = 0; c < n; c++) if (qr.isDark(r, c)) d += `M${c} ${r}h1v1h-1z`
    return { d, n }
  }, [value])
  const pad = 2
  return (
    <svg width={size} height={size} viewBox={`${-pad} ${-pad} ${path.n + pad * 2} ${path.n + pad * 2}`} shapeRendering="crispEdges" className="rounded-xl bg-white">
      <rect x={-pad} y={-pad} width={path.n + pad * 2} height={path.n + pad * 2} fill="#fff" />
      <path d={path.d} fill="#0f172a" />
    </svg>
  )
}

// Primary call-to-action. In Telegram mode it is rendered as the native-looking MainButton.
export function MainAction({ children, onClick, disabled, icon: Icon, variant = 'primary' }) {
  const { mode, mainSlot, native } = useView()
  const clickRef = useRef(onClick)
  clickRef.current = onClick
  const useNative = native && variant === 'primary' && window.Telegram?.WebApp?.MainButton
  useEffect(() => {
    if (!useNative) return
    const mb = window.Telegram.WebApp.MainButton
    const h = () => { if (!disabled) clickRef.current?.() }
    mb.setParams({ text: String(children), color: disabled ? '#CBD5E1' : '#5A9E1A', text_color: '#FFFFFF', is_active: !disabled, is_visible: true })
    mb.onClick(h)
    return () => { mb.offClick(h); mb.hide() }
  }, [useNative, children, disabled])
  if (useNative) return null
  if (mode === 'tg' && mainSlot && variant === 'primary') {
    return createPortal(
      <button type="button" onClick={onClick} disabled={disabled}
        className="w-full h-12 flex items-center justify-center gap-2 font-semibold text-[15px] text-white bg-[#5A9E1A] active:brightness-90 disabled:bg-slate-300 disabled:text-slate-500 transition">
        {Icon && <Icon size={18} />}{children}
      </button>,
      mainSlot
    )
  }
  return (
    <button type="button" onClick={onClick} disabled={disabled}
      className="w-full h-12 rounded-2xl flex items-center justify-center gap-2 font-semibold text-white bg-gradient-to-b from-[#74B816] to-[#5A9E1A] shadow-[0_6px_18px_-6px_rgba(90,158,26,.7)] hover:brightness-105 active:scale-[.99] disabled:from-slate-300 disabled:to-slate-300 disabled:shadow-none disabled:text-slate-500 transition">
      {Icon && <Icon size={18} />}{children}
    </button>
  )
}

export function DemoBadge({ className = '' }) {
  const { t } = useT()
  return (
    <span className={`inline-flex items-center rounded-md bg-amber-100 px-1.5 py-0.5 text-[10px] font-bold tracking-wider text-amber-800 ring-1 ring-amber-200 ${className}`}>
      {t('demo')}
    </span>
  )
}

export function Modal({ open, onClose, title, children, wide = false }) {
  useEffect(() => {
    if (!open) return
    const h = (e) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', h)
    return () => window.removeEventListener('keydown', h)
  }, [open, onClose])
  if (!open) return null
  return (
    <div className="fixed inset-0 z-50 grid place-items-center bg-slate-900/50 p-4 backdrop-blur-sm" onClick={onClose}>
      <div onClick={(e) => e.stopPropagation()}
        className={`animate-pop w-full ${wide ? 'max-w-3xl' : 'max-w-md'} max-h-[90vh] overflow-hidden rounded-2xl bg-white shadow-2xl flex flex-col`}>
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-3.5">
          <div className="font-semibold">{title}</div>
          <button onClick={onClose} className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100"><X size={18} /></button>
        </div>
        <div className="overflow-auto">{children}</div>
      </div>
    </div>
  )
}

export function Field({ label, children, hint, error, ok }) {
  return (
    <label className="block">
      <div className="mb-1.5 text-[13px] font-medium text-slate-600">{label}</div>
      {children}
      {error && <div className="mt-1 text-xs text-rose-600">{error}</div>}
      {!error && ok && <div className="mt-1 text-xs text-leaf-deep">{ok}</div>}
      {!error && !ok && hint && <div className="mt-1 text-xs text-slate-400">{hint}</div>}
    </label>
  )
}

export const inputCls =
  'w-full h-12 rounded-xl border border-slate-200 bg-white px-3.5 text-[15px] outline-none transition placeholder:text-slate-400 focus:border-sky-400 focus:ring-4 focus:ring-sky-100'
