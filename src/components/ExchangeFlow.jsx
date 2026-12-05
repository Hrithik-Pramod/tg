import { useEffect, useMemo, useRef, useState } from 'react'
import {
  ArrowDownUp, ChevronDown, ArrowLeft, ShieldCheck, Clock, Lock, Wallet, CreditCard, Smartphone, Banknote,
  CheckCircle2, Circle, Loader2, Send, Sparkles, AlertTriangle, Star, Gift, RefreshCw, Zap, Info, MapPin, XCircle,
} from 'lucide-react'
import {
  CURRENCIES, byCode, quote, limitsFor, tierFor, nextTier, TIERS, roundTo, genOrderId, DEPOSIT, SAMPLE_REQUISITES,
  VALIDATORS, validCard, validPhone, LOCK_MINUTES, priceUSD,
} from '../data'
import { useT, curName, curSub } from '../i18n'
import { useSettings, useNow, addOrder, actions, useOrders, useStored, KEYS } from '../store'
import { CurrencyIcon, CopyButton, QRCode, MainAction, DemoBadge, Field, inputCls, useView } from './ui'

const TIER_STYLE = {
  standard: 'bg-slate-100 text-slate-600 ring-slate-200',
  silver: 'bg-gradient-to-r from-slate-100 to-slate-200 text-slate-700 ring-slate-300',
  vip: 'bg-gradient-to-r from-amber-100 to-lime-100 text-amber-800 ring-amber-300',
}
const tierName = (t, id) => t(id === 'vip' ? 'tierVip' : id === 'silver' ? 'tierSilver' : 'tierStandard')

export function fmtAmount(fmt, n, c) {
  return `${fmt(n, c.dp)} ${c.unit}`
}

export function fmtRate(fmt, rate, from, to) {
  if (rate >= 1) return `1 ${from.unit} = ${fmt(rate, rate > 1000 ? 2 : 4)} ${to.unit}`
  return `${fmt(1 / rate, 1 / rate > 1000 ? 2 : 4)} ${from.unit} = 1 ${to.unit}`
}

export function isExpired(o, now) {
  return o.status === 'awaiting_payment' && now > o.createdAt + LOCK_MINUTES * 60000
}

// ----------------------------------------------------------------------------
export default function ExchangeFlow({ tgUser }) {
  const { mode } = useView()
  const orders = useOrders()
  const [activeId, setActiveId] = useStored(KEYS.active(mode), null)
  const active = orders.find((o) => o.id === activeId)
  const [stage, setStage] = useState('calc')
  const [draft, setDraft] = useState({ from: 'USDTTRC20', to: 'SBERRUB', amount: 1500 })

  const now = useNow(1000)
  let view = stage
  if (active) {
    if (isExpired(active, now)) view = 'expired'
    else if (active.status === 'awaiting_payment') view = 'pay'
    else view = 'track'
  }
  const brandStep = { calc: 0, details: 0, pay: 1, expired: 1, track: active?.status === 'completed' ? 3 : 2 }[view]

  const reset = () => { setActiveId(null); setStage('calc') }

  return (
    <div className="space-y-4">
      <BrandSteps current={brandStep} />
      <div key={view + (active?.id || '')} className="animate-slidein">
        {view === 'calc' && <Calculator draft={draft} setDraft={setDraft} onNext={() => setStage('details')} />}
        {view === 'details' && (
          <Details draft={draft} tgUser={tgUser} onBack={() => setStage('calc')}
            onCreate={(order) => { addOrder({ ...order, source: mode }); setActiveId(order.id); setStage('calc') }} />
        )}
        {view === 'pay' && <Payment order={active} now={now} onCancel={() => { actions.cancel(active.id); reset() }} />}
        {view === 'expired' && <Ended icon={Clock} title="expiredTitle" text="expiredText" onNew={reset} />}
        {view === 'track' && active.status === 'cancelled' && <Ended icon={XCircle} title="cancelledTitle" onNew={reset} />}
        {view === 'track' && active.status !== 'cancelled' && <Tracker order={active} now={now} onNew={reset} />}
      </div>
    </div>
  )
}

function BrandSteps({ current }) {
  const { t } = useT()
  const { mode } = useView()
  const steps = ['stepCreate', 'stepPay', 'stepReceive', 'stepSmile']
  return (
    <div className="flex items-center gap-1">
      {steps.map((s, i) => (
        <div key={s} className="flex flex-1 items-center gap-1.5 min-w-0">
          <div className={`grid h-6 w-6 shrink-0 place-items-center rounded-full text-[11px] font-bold transition
            ${i < current ? 'bg-leaf text-white' : i === current ? 'bg-leaf-soft text-leaf-deep ring-2 ring-leaf' : 'bg-slate-100 text-slate-400'}`}>
            {i < current ? '✓' : i + 1}
          </div>
          <div className={`text-[12px] font-semibold ${i === current ? 'shrink-0 whitespace-nowrap text-slate-900' : 'truncate text-slate-400'} ${i !== current ? (mode === 'tg' ? 'hidden' : 'hidden sm:block') : ''}`}>{t(s)}</div>
          {i < 3 && <div className={`h-px flex-1 ${i < current ? 'bg-leaf' : 'bg-slate-200'}`} />}
        </div>
      ))}
    </div>
  )
}

// ----------------------------------------------------------------------------
function CurrencySelect({ value, onChange, exclude }) {
  const { lang } = useT()
  const [open, setOpen] = useState(false)
  const ref = useRef(null)
  const c = byCode[value]
  useEffect(() => {
    const h = (e) => ref.current && !ref.current.contains(e.target) && setOpen(false)
    document.addEventListener('mousedown', h)
    return () => document.removeEventListener('mousedown', h)
  }, [])
  return (
    <div ref={ref} className="relative">
      <button type="button" onClick={() => setOpen(!open)}
        className="flex items-center gap-2 rounded-xl bg-white px-2.5 py-2 ring-1 ring-slate-200 hover:ring-sky-300 transition min-w-[128px] sm:min-w-[150px]">
        <CurrencyIcon c={c} size={28} />
        <div className="text-left leading-tight min-w-0">
          <div className="text-[14px] font-semibold truncate">{curName(c, lang)}</div>
          <div className="text-[11px] text-slate-500">{curSub(c, lang)}</div>
        </div>
        <ChevronDown size={16} className="ml-auto text-slate-400" />
      </button>
      {open && (
        <div className="absolute z-30 mt-1.5 w-64 max-h-80 overflow-auto rounded-xl bg-white p-1 shadow-xl ring-1 ring-slate-200 animate-pop">
          {CURRENCIES.map((o) => (
            <button key={o.code} type="button" disabled={o.code === exclude}
              onClick={() => { onChange(o.code); setOpen(false) }}
              className={`flex w-full items-center gap-2.5 rounded-lg px-2 py-2 text-left hover:bg-sky-soft disabled:opacity-40 ${o.code === value ? 'bg-sky-soft' : ''}`}>
              <CurrencyIcon c={o} size={28} />
              <div className="min-w-0 flex-1">
                <div className="text-sm font-semibold">{curName(o, lang)}</div>
                <div className="text-[11px] text-slate-500">{curSub(o, lang)} · <span className="font-mono">{o.code}</span></div>
              </div>
              {o.code === value && <CheckCircle2 size={16} className="text-leaf" />}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}

function AmountBox({ label, code, onCode, exclude, amount, onAmount, footer, highlight }) {
  const c = byCode[code]
  return (
    <div className={`rounded-2xl p-3.5 ring-1 transition ${highlight ? 'bg-gradient-to-br from-leaf-soft/60 to-white ring-lime-200' : 'bg-sky-soft/50 ring-sky-100'}`}>
      <div className="mb-2 text-[12px] font-semibold uppercase tracking-wide text-slate-500">{label}</div>
      <div className="flex items-center gap-2">
        <input type="text" inputMode="decimal" value={amount}
          onChange={(e) => onAmount(e.target.value.replace(',', '.').replace(/[^0-9.]/g, ''))}
          className="min-w-0 flex-1 bg-transparent text-[26px] font-bold tracking-tight outline-none" placeholder="0" />
        <CurrencySelect value={code} onChange={onCode} exclude={exclude} />
      </div>
      {footer && <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-[12px] text-slate-500">{footer}</div>}
      <span className="sr-only">{c.code}</span>
    </div>
  )
}

function Calculator({ draft, setDraft, onNext }) {
  const { t, fmt, lang } = useT()
  const [settings] = useSettings()
  const now = useNow(3000)
  const from = byCode[draft.from], to = byCode[draft.to]
  const [recvText, setRecvText] = useState(null) // non-null while the user types in "receive"

  const amountFrom = parseFloat(draft.amount) || 0
  const q = quote(draft.from, draft.to, amountFrom, settings, now)
  const lim = limitsFor(draft.from, draft.to, settings, now)
  const reserveTo = settings.reserves[draft.to] || 0

  const onRecv = (v) => {
    setRecvText(v)
    const target = parseFloat(v) || 0
    // invert the quote (tier depends on the send amount, so iterate twice)
    let guess = target / q.rate
    for (let i = 0; i < 2; i++) guess = target / quote(draft.from, draft.to, guess, settings, now).rate
    setDraft({ ...draft, amount: guess ? String(roundTo(guess, from.dp)) : '' })
  }

  const err = amountFrom > 0 && amountFrom < lim.min ? t('belowMin') : amountFrom > lim.max ? t('aboveMax') : null
  const nt = nextTier(q.usd)
  const curTierIdx = TIERS.indexOf(q.tier)
  const progress = nt ? Math.min(100, ((q.usd - q.tier.min) / (nt.min - q.tier.min)) * 100) : 100
  const needUSD = nt ? nt.min - q.usd : 0
  const needFrom = needUSD / priceUSD(draft.from, now)

  return (
    <div className="space-y-3">
      <AmountBox label={t('youSend')} code={draft.from} exclude={draft.to} amount={draft.amount}
        onCode={(c) => { setRecvText(null); setDraft({ ...draft, from: c, amount: String(roundTo(q.usd / priceUSD(c, now), byCode[c].dp)) }) }}
        onAmount={(v) => { setRecvText(null); setDraft({ ...draft, amount: v }) }}
        footer={<>
          <span>{t('min')} {fmtAmount(fmt, lim.min, from)}</span>
          <span>{t('max')} {fmtAmount(fmt, lim.max, from)}</span>
        </>} />

      <div className="relative -my-1 flex justify-center">
        <button type="button" onClick={() => { setRecvText(null); setDraft({ from: draft.to, to: draft.from, amount: String(roundTo(q.amountTo, to.dp)) }) }}
          className="z-10 grid h-10 w-10 place-items-center rounded-full bg-white text-leaf shadow-md ring-1 ring-slate-200 hover:rotate-180 transition duration-300">
          <ArrowDownUp size={18} />
        </button>
      </div>

      <AmountBox label={t('youReceive')} code={draft.to} exclude={draft.from} highlight
        amount={recvText ?? (amountFrom ? String(roundTo(q.amountTo, to.dp)) : '')}
        onCode={(c) => { setRecvText(null); setDraft({ ...draft, to: c }) }}
        onAmount={onRecv}
        footer={<span>{t('reserve')}: <b className="text-slate-700">{fmtAmount(fmt, reserveTo, to)}</b></span>} />

      {err && <div className="flex items-center gap-2 rounded-xl bg-rose-50 px-3 py-2 text-sm text-rose-700"><AlertTriangle size={16} />{err}</div>}

      <div className="rounded-2xl bg-white p-3.5 ring-1 ring-slate-100">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="text-sm">
            <span className="text-slate-500">{t('rate')}: </span>
            <b>{fmtRate(fmt, q.rate, from, to)}</b>
          </div>
          <div className="flex items-center gap-1.5 text-[11px] text-slate-500">
            <span className="relative flex h-2 w-2"><span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-leaf opacity-60" /><span className="relative inline-flex h-2 w-2 rounded-full bg-leaf" /></span>
            {t('demoRates')}
          </div>
        </div>
        <div className="mt-3 flex items-center gap-2">
          {TIERS.map((tr, i) => (
            <span key={tr.id} className={`rounded-full px-2.5 py-1 text-[11px] font-bold ring-1 transition ${i === curTierIdx ? TIER_STYLE[tr.id] + ' scale-105' : 'bg-white text-slate-300 ring-slate-100'}`}>
              {tierName(t, tr.id)}{tr.bonus ? ` +${tr.bonus}%` : ''}
            </span>
          ))}
        </div>
        <div className="mt-3 h-2 overflow-hidden rounded-full bg-slate-100">
          <div className="h-full rounded-full bg-gradient-to-r from-sky-brand to-leaf transition-all duration-500" style={{ width: `${progress}%` }} />
        </div>
        <div className="mt-1.5 flex items-center gap-1.5 text-[12px] text-slate-500">
          <Sparkles size={13} className="text-leaf" />
          {nt ? t('toNextTier', { tier: `${tierName(t, nt.id)} +${nt.bonus}%`, amount: fmtAmount(fmt, needFrom, from) }) : t('maxTier')}
          {q.tier.bonus > 0 && <span className="ml-auto font-semibold text-leaf-deep">+{q.tier.bonus}% {t('tierBetter')}</span>}
        </div>
      </div>

      <MainAction onClick={onNext} disabled={!amountFrom || !!err} icon={Zap}>{t('continue')}</MainAction>
    </div>
  )
}

// ----------------------------------------------------------------------------
const SBP_BANKS = ['Сбербанк', 'Т-Банк', 'Альфа-Банк', 'ВТБ', 'Райффайзен', 'Озон Банк']

function Details({ draft, tgUser, onBack, onCreate }) {
  const { t, fmt, lang } = useT()
  const [settings] = useSettings()
  const now = useNow(3000)
  const from = byCode[draft.from], to = byCode[draft.to]
  const amountFrom = parseFloat(draft.amount) || 0
  const q = quote(draft.from, draft.to, amountFrom, settings, now)
  const [f, setF] = useState({ address: '', card: '', phone: '', bank: SBP_BANKS[0], name: '', city: 'moscow', contact: tgUser?.username ? '@' + tgUser.username : '', agree: true })
  const set = (k) => (e) => setF({ ...f, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value })

  const addrValid = to.type === 'crypto' ? VALIDATORS[to.code].test(f.address.trim()) : true
  const contactValid = /^@[A-Za-z0-9_]{4,32}$/.test(f.contact.trim()) || /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(f.contact.trim())
  const nameNeeded = to.type !== 'crypto'
  const valid =
    contactValid && f.agree &&
    (to.type !== 'crypto' || addrValid) &&
    (to.type !== 'card' || validCard(f.card)) &&
    (to.type !== 'sbp' && to.type !== 'cash' || validPhone(f.phone)) &&
    (!nameNeeded || f.name.trim().split(/\s+/).length >= 2)

  const fillDemo = () => setF({
    ...f,
    address: SAMPLE_REQUISITES.crypto[to.code] || '',
    card: SAMPLE_REQUISITES.card,
    phone: SAMPLE_REQUISITES.phone,
    name: SAMPLE_REQUISITES.name[lang],
    contact: f.contact || '@demo_client',
  })

  const create = () => {
    const requisites = {
      crypto: { address: f.address.trim(), network: to.network },
      card: { card: f.card, name: f.name },
      sbp: { phone: f.phone, bank: f.bank, name: f.name },
      cash: { city: f.city, phone: f.phone, name: f.name },
    }[to.type]
    onCreate({
      id: genOrderId(),
      createdAt: Date.now(),
      from: draft.from, to: draft.to,
      amountFrom: roundTo(amountFrom, from.dp),
      amountTo: roundTo(q.amountTo, to.dp),
      rate: q.rate, usd: q.usd, tier: q.tier.id, tierBonus: q.tier.bonus,
      requisites, contact: f.contact.trim(),
      client: tgUser ? { tgId: tgUser.id, name: tgUser.first_name, username: tgUser.username } : null,
      visitCode: String(Math.floor(1000 + Math.random() * 8999)),
      status: 'awaiting_payment',
      history: [{ status: 'created', at: Date.now() }, { status: 'awaiting_payment', at: Date.now() }],
    })
  }

  return (
    <div className="space-y-4">
      <button type="button" onClick={onBack} className="inline-flex items-center gap-1 text-sm font-medium text-slate-500 hover:text-slate-800">
        <ArrowLeft size={16} /> {t('back')}
      </button>

      <div className="flex items-center gap-3 rounded-2xl bg-sky-soft/60 p-3 ring-1 ring-sky-100">
        <CurrencyIcon c={from} size={30} />
        <div className="min-w-0 flex-1 text-sm">
          <div className="font-bold">{fmtAmount(fmt, amountFrom, from)} → {fmtAmount(fmt, q.amountTo, to)}</div>
          <div className="text-xs text-slate-500">{fmtRate(fmt, q.rate, from, to)}{q.tier.bonus ? ` · ${tierName(t, q.tier.id)} +${q.tier.bonus}%` : ''}</div>
        </div>
        <CurrencyIcon c={to} size={30} />
      </div>

      <div className="flex items-center justify-between">
        <div className="font-semibold">{t('requisites')}</div>
        <button type="button" onClick={fillDemo} className="inline-flex items-center gap-1 rounded-lg bg-amber-50 px-2 py-1 text-xs font-semibold text-amber-700 ring-1 ring-amber-200 hover:bg-amber-100">
          <Sparkles size={13} /> {t('fillDemo')}
        </button>
      </div>

      {to.type === 'crypto' && (
        <Field label={<span className="flex items-center gap-2">{t('walletAddress', { coin: to.unit })}<span className="rounded-md bg-sky-soft px-1.5 py-0.5 text-[10px] font-bold text-sky-800">{t('network')}: {to.network}</span></span>}
          error={f.address && !addrValid ? t('addrBad') : null} ok={f.address && addrValid ? t('addrOk') : null}>
          <div className="relative">
            <Wallet size={17} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
            <input value={f.address} onChange={set('address')} placeholder={to.code === 'BTC' ? 'bc1q…' : to.code === 'GRAM' ? 'UQ… / EQ…' : 'T…'}
              className={inputCls + ' pl-10 font-mono text-[13px]'} spellCheck={false} />
          </div>
        </Field>
      )}

      {to.type === 'card' && (
        <Field label={t('cardNumber')} error={f.card && !validCard(f.card) ? '16–19' : null}>
          <div className="relative">
            <CreditCard size={17} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
            <input value={f.card} inputMode="numeric" placeholder="0000 0000 0000 0000"
              onChange={(e) => setF({ ...f, card: e.target.value.replace(/\D/g, '').slice(0, 19).replace(/(.{4})/g, '$1 ').trim() })}
              className={inputCls + ' pl-10 font-mono tracking-wider'} />
          </div>
        </Field>
      )}

      {to.type === 'sbp' && (
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label={t('sbpPhone')}>
            <div className="relative">
              <Smartphone size={17} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
              <input value={f.phone} onChange={set('phone')} placeholder="+7 900 000-00-00" inputMode="tel" className={inputCls + ' pl-10'} />
            </div>
          </Field>
          <Field label={t('sbpBank')}>
            <select value={f.bank} onChange={set('bank')} className={inputCls}>{SBP_BANKS.map((b) => <option key={b}>{b}</option>)}</select>
          </Field>
        </div>
      )}

      {to.type === 'cash' && (
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label={t('city')}>
            <div className="grid grid-cols-2 gap-2">
              {['moscow', 'dubai'].map((c) => (
                <button key={c} type="button" onClick={() => setF({ ...f, city: c })}
                  className={`h-12 rounded-xl text-sm font-semibold ring-1 transition ${f.city === c ? 'bg-leaf-soft text-leaf-deep ring-leaf' : 'bg-white ring-slate-200'}`}>
                  <MapPin size={14} className="mr-1 inline" />{t(c)}
                </button>
              ))}
            </div>
          </Field>
          <Field label={t('contactPhone')}>
            <input value={f.phone} onChange={set('phone')} placeholder="+7 / +971 …" inputMode="tel" className={inputCls} />
          </Field>
        </div>
      )}

      {nameNeeded && (
        <Field label={t('fullName')}>
          <input value={f.name} onChange={set('name')} placeholder={lang === 'ru' ? 'Иванов Иван Иванович' : 'John Smith'} className={inputCls} />
        </Field>
      )}

      <Field label={t('contact')} hint={t('contactHint')} error={f.contact && !contactValid ? '@username / email' : null}>
        <div className="relative">
          <Send size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-sky-500" />
          <input value={f.contact} onChange={set('contact')} placeholder="@username" className={inputCls + ' pl-10'} />
        </div>
      </Field>

      <label className="flex items-start gap-2.5 text-[13px] text-slate-600">
        <input type="checkbox" checked={f.agree} onChange={set('agree')} className="mt-0.5 h-4 w-4 accent-[#65A30D]" />
        <span>{t('agree')}</span>
      </label>

      <MainAction onClick={create} disabled={!valid} icon={CheckCircle2}>{t('createOrder')}</MainAction>
    </div>
  )
}

// ----------------------------------------------------------------------------
function Countdown({ order, now }) {
  const { t } = useT()
  const total = LOCK_MINUTES * 60
  const left = Math.max(0, Math.round((order.createdAt + total * 1000 - now) / 1000))
  const mm = String(Math.floor(left / 60)).padStart(2, '0'), ss = String(left % 60).padStart(2, '0')
  const pct = left / total
  const r = 22, C = 2 * Math.PI * r
  return (
    <div className="flex items-center gap-3">
      <svg width="54" height="54" viewBox="0 0 54 54" className="-rotate-90">
        <circle cx="27" cy="27" r={r} stroke="#E0F2FE" strokeWidth="5" fill="none" />
        <circle cx="27" cy="27" r={r} stroke={left < 180 ? '#f43f5e' : '#65A30D'} strokeWidth="5" fill="none" strokeLinecap="round"
          strokeDasharray={C} strokeDashoffset={C * (1 - pct)} style={{ transition: 'stroke-dashoffset 1s linear' }} />
      </svg>
      <div>
        <div className={`font-mono text-2xl font-bold tabular-nums ${left < 180 ? 'text-rose-600' : 'text-slate-900'}`}>{mm}:{ss}</div>
        <div className="text-[11px] text-slate-500">{t('timeLeft')}</div>
      </div>
    </div>
  )
}

function CopyRow({ label, value, mono = true, big = false }) {
  return (
    <div className="rounded-xl bg-slate-50 p-3 ring-1 ring-slate-100">
      <div className="mb-1 text-[11px] font-medium uppercase tracking-wide text-slate-500">{label}</div>
      <div className="flex items-center gap-2">
        <div className={`min-w-0 flex-1 break-all ${mono ? 'font-mono' : ''} ${big ? 'text-xl font-bold' : 'text-[14px] font-semibold'}`}>{value}</div>
        <CopyButton value={value} compact />
      </div>
    </div>
  )
}

function Payment({ order, now, onCancel }) {
  const { t, fmt, lang } = useT()
  const { mode } = useView()
  const from = byCode[order.from], to = byCode[order.to]
  const amountStr = `${fmt(order.amountFrom, from.dp)}`
  const addr = DEPOSIT[order.from]

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-3 rounded-2xl bg-gradient-to-r from-sky-soft to-white p-3.5 ring-1 ring-sky-100">
        <div>
          <div className="text-[11px] font-medium uppercase tracking-wide text-slate-500">{t('order')}</div>
          <div className="font-mono text-lg font-bold">#{order.id}</div>
          <div className="mt-0.5 inline-flex items-center gap-1 text-[11px] font-semibold text-leaf-deep"><Lock size={12} />{t('rateLocked')}: {fmtRate(fmt, order.rate, from, to)}</div>
        </div>
        <Countdown order={order} now={now} />
      </div>

      <div className="text-sm font-semibold text-slate-700">{t('payInstr')}</div>
      <CopyRow label={t('exactAmount')} value={`${amountStr} ${from.unit}`} big mono={false} />

      {from.type === 'crypto' && (
        <div className={`flex flex-col items-center gap-3 rounded-2xl bg-white p-4 ring-1 ring-slate-100 ${mode === 'tg' ? '' : 'sm:flex-row sm:items-start'}`}>
          <div className="relative rounded-2xl p-2 ring-1 ring-slate-100">
            <QRCode value={addr} size={150} />
            <div className="absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2"><CurrencyIcon c={from} size={30} /></div>
          </div>
          <div className="w-full min-w-0 flex-1 space-y-2">
            <div className="flex items-center gap-2 text-xs"><span className="rounded-md bg-sky-soft px-1.5 py-0.5 font-bold text-sky-800">{t('network')}: {from.network}</span></div>
            <CopyRow label={t('depositAddr')} value={addr} />
            <div className="flex items-center gap-1.5 text-[11px] font-semibold text-amber-700"><AlertTriangle size={13} />{t('notRealAddr')}</div>
          </div>
        </div>
      )}
      {from.type === 'card' && (
        <div className="space-y-2">
          <CopyRow label={t('payCard')} value={addr} />
          <div className="grid grid-cols-2 gap-2">
            <CopyRow label={t('bank')} value={from.bank[lang]} mono={false} />
            <CopyRow label={t('recipient')} value={t('demoRecipient')} mono={false} />
          </div>
          <div className="flex items-center gap-1.5 text-[11px] font-semibold text-amber-700"><AlertTriangle size={13} />{t('notRealAddr')}</div>
        </div>
      )}
      {from.type === 'sbp' && (
        <div className="space-y-2">
          <CopyRow label={t('paySbp')} value={addr} />
          <div className="grid grid-cols-2 gap-2">
            <CopyRow label={t('bank')} value={lang === 'ru' ? 'Сбербанк (демо)' : 'Sberbank (demo)'} mono={false} />
            <CopyRow label={t('recipient')} value={t('demoRecipient')} mono={false} />
          </div>
          <div className="flex items-center gap-1.5 text-[11px] font-semibold text-amber-700"><AlertTriangle size={13} />{t('notRealAddr')}</div>
        </div>
      )}
      {from.type === 'cash' && (
        <div className="rounded-2xl bg-white p-4 ring-1 ring-slate-100">
          <div className="flex items-center gap-2 font-semibold"><Banknote size={18} className="text-leaf" />{t('cashOffice')}</div>
          <div className="mt-1 text-sm text-slate-500">{t('cashOfficeD')}</div>
          <div className="mt-3"><CopyRow label={t('visitCode')} value={order.visitCode} big /></div>
        </div>
      )}

      <div className="flex items-center justify-between rounded-xl bg-leaf-soft/50 px-3.5 py-2.5 text-sm ring-1 ring-lime-200">
        <span className="text-slate-600">{t('youGet')}</span>
        <b>{fmtAmount(fmt, order.amountTo, to)}</b>
      </div>

      <MainAction onClick={() => actions.claimPaid(order.id)} icon={CheckCircle2}>{t('iPaid')}</MainAction>

      <div className="rounded-2xl border-2 border-dashed border-amber-300 bg-amber-50/60 p-3">
        <div className="mb-2 flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-amber-700"><Sparkles size={12} />{t('demoHelper')}</div>
        <button type="button" onClick={() => actions.paymentReceived(order.id)}
          className="flex h-10 w-full items-center justify-center gap-2 rounded-xl bg-white text-sm font-semibold text-amber-800 ring-1 ring-amber-300 hover:bg-amber-100">
          <Zap size={15} />{t('simulate')}
        </button>
      </div>

      <button type="button" onClick={onCancel} className="mx-auto block text-xs font-medium text-slate-400 hover:text-rose-600">{t('cancelOrder')}</button>
    </div>
  )
}

// ----------------------------------------------------------------------------
function Tracker({ order, now, onNew }) {
  const { t, fmt } = useT()
  const from = byCode[order.from], to = byCode[order.to]
  const s = order.status
  const flagged = s === 'flagged'
  const stepIdx = { checking: 2, payout_sent: 3, completed: 5, flagged: 2 }[s] ?? 1
  const recvSec = order.paymentReceivedAt ? (now - order.paymentReceivedAt) / 1000 : 0
  const conf = from.type === 'crypto' ? Math.min(3, Math.floor(recvSec / 1.5)) : null

  const steps = [
    { key: 'stCreated', at: order.createdAt },
    { key: 'stAwaiting', at: order.paymentReceivedAt || order.paidClaimedAt },
    { key: 'stAml' },
    { key: 'stPayout', at: order.payoutAt },
    { key: 'stDone', at: order.completedAt },
  ]

  if (s === 'completed') return <Completed order={order} onNew={onNew} />

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between rounded-2xl bg-gradient-to-r from-sky-soft to-white p-3.5 ring-1 ring-sky-100">
        <div>
          <div className="text-[11px] font-medium uppercase tracking-wide text-slate-500">{t('order')}</div>
          <div className="font-mono text-lg font-bold">#{order.id}</div>
        </div>
        <div className="text-right text-sm">
          <div className="font-bold">{fmtAmount(fmt, order.amountTo, to)}</div>
          <div className="text-xs text-slate-500">{fmtAmount(fmt, order.amountFrom, from)}</div>
        </div>
      </div>

      <ol className="relative space-y-0">
        {steps.map((st, i) => {
          const done = i < stepIdx
          const current = i === stepIdx
          const bad = flagged && i === 2
          return (
            <li key={st.key} className="relative flex gap-3 pb-5 last:pb-0">
              {i < steps.length - 1 && <div className={`absolute left-[13px] top-7 h-[calc(100%-24px)] w-0.5 ${done ? 'bg-leaf' : 'bg-slate-200'}`} />}
              <div className="relative z-10 mt-0.5">
                {bad ? <AlertTriangle size={28} className="rounded-full bg-rose-100 p-1 text-rose-600" />
                  : done ? <CheckCircle2 size={28} className="rounded-full bg-white text-leaf" fill="#ECFCCB" />
                    : current ? <Loader2 size={28} className="animate-spin rounded-full bg-sky-soft p-1 text-sky-600" />
                      : <Circle size={28} className="text-slate-200" />}
              </div>
              <div className="min-w-0 flex-1 pt-1">
                <div className={`text-[15px] font-semibold ${bad ? 'text-rose-700' : done || current ? 'text-slate-900' : 'text-slate-400'}`}>{t(st.key)}</div>
                {st.at && (done || current) && <div className="text-[11px] text-slate-400">{new Date(st.at).toLocaleTimeString()}</div>}

                {i === 1 && current && <div className="mt-1 text-xs text-slate-500">{t('waitingConfirm')}</div>}
                {i === 2 && (done || current) && (
                  <div className="mt-2 space-y-2">
                    {order.paidClaimedAt && !order.paymentReceivedAt && !flagged && (
                      <div className="text-xs text-slate-500">{t('waitingConfirm')}</div>
                    )}
                    {conf !== null && order.paymentReceivedAt && (
                      <div className="flex items-center gap-2 text-xs text-slate-600">
                        <span>{t('confirmations')}:</span>
                        <div className="flex gap-1">{[0, 1, 2].map((k) => <span key={k} className={`h-1.5 w-6 rounded-full ${k < conf ? 'bg-leaf' : 'bg-slate-200'}`} />)}</div>
                        <b>{conf}/3</b>
                      </div>
                    )}
                    {order.aml && (
                      <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-bold ring-1 ${order.aml.level === 'high' ? 'bg-rose-50 text-rose-700 ring-rose-200' : 'bg-leaf-soft text-leaf-deep ring-lime-300'}`}>
                        <ShieldCheck size={14} />{t(order.aml.level === 'high' ? 'amlHigh' : 'amlLow', { score: order.aml.score })}
                      </span>
                    )}
                  </div>
                )}
                {i === 3 && order.txid && (
                  <div className="mt-1.5 flex items-center gap-2 text-xs text-slate-500">
                    <span>{t('txid')}:</span>
                    <span className="truncate font-mono">{order.txid.slice(0, 10)}…{order.txid.slice(-6)}</span>
                    <CopyButton value={order.txid} compact />
                  </div>
                )}
              </div>
            </li>
          )
        })}
      </ol>

      {flagged && (
        <div className="rounded-2xl bg-rose-50 p-4 ring-1 ring-rose-200">
          <div className="flex items-center gap-2 font-semibold text-rose-800"><AlertTriangle size={18} />{t('flaggedTitle')}</div>
          <div className="mt-1 text-sm text-rose-700/90">{t('flaggedText')}</div>
        </div>
      )}
      {s === 'checking' && (
        <div className="flex gap-2 rounded-xl border border-dashed border-sky-300 bg-sky-soft/50 p-3 text-xs text-sky-900">
          <Info size={15} className="mt-0.5 shrink-0" />{t('operatorHint')}
        </div>
      )}
    </div>
  )
}

function Completed({ order, onNew }) {
  const { t, fmt, lang } = useT()
  const from = byCode[order.from], to = byCode[order.to]
  const [ref, setRef] = useState(null)
  const [stars, setStars] = useState(order.review?.stars || 5)
  const [text, setText] = useState('')
  const target = order.requisites?.address || order.requisites?.card || order.requisites?.phone || (order.requisites?.city && t(order.requisites.city))
  const mask = (v) => (v && v.length > 12 ? v.slice(0, 6) + '…' + v.slice(-4) : v)

  return (
    <div className="space-y-4">
      <div className="relative overflow-hidden rounded-3xl bg-gradient-to-br from-leaf-soft via-white to-sky-soft p-5 text-center ring-1 ring-lime-200">
        <div className="pointer-events-none absolute inset-0 opacity-40" style={{ backgroundImage: 'radial-gradient(circle at 20% 20%, #bef264 0 6px, transparent 7px), radial-gradient(circle at 80% 30%, #7dd3fc 0 5px, transparent 6px), radial-gradient(circle at 65% 80%, #fde68a 0 6px, transparent 7px), radial-gradient(circle at 15% 75%, #7dd3fc 0 4px, transparent 5px)' }} />
        <div className="relative mx-auto grid h-16 w-16 place-items-center rounded-full bg-white text-4xl shadow-md animate-pop">😊</div>
        <div className="relative mt-3 text-xl font-extrabold">{t('smileTitle')}</div>
        <div className="relative mt-1 text-sm text-slate-600">{t('smileText')}</div>
      </div>

      <div className="rounded-2xl bg-white p-4 ring-1 ring-slate-100">
        <div className="mb-2 flex items-center justify-between">
          <div className="font-semibold">{t('receipt')}</div>
          <span className="font-mono text-xs text-slate-500">#{order.id}</span>
        </div>
        <dl className="space-y-1.5 text-sm">
          {[
            [t('sent'), fmtAmount(fmt, order.amountFrom, from)],
            [t('received'), fmtAmount(fmt, order.amountTo, to)],
            [t('rate'), fmtRate(fmt, order.rate, from, to)],
            [t('to'), mask(target)],
            [t('txid'), order.txid ? order.txid.slice(0, 12) + '…' : '—'],
            [t('date'), new Date(order.completedAt || Date.now()).toLocaleString(lang === 'ru' ? 'ru-RU' : 'en-GB')],
          ].map(([k, v]) => (
            <div key={k} className="flex justify-between gap-3"><dt className="text-slate-500">{k}</dt><dd className="truncate text-right font-semibold">{v}</dd></div>
          ))}
          {order.aml && <div className="pt-1"><span className="inline-flex items-center gap-1 rounded-full bg-leaf-soft px-2 py-0.5 text-[11px] font-bold text-leaf-deep"><ShieldCheck size={12} />{t('amlLow', { score: order.aml.score })}</span></div>}
        </dl>
      </div>

      <div className="rounded-2xl bg-white p-4 ring-1 ring-slate-100">
        <div className="flex items-center gap-2 font-semibold"><Gift size={18} className="text-leaf" />{t('referral')}</div>
        <div className="mt-0.5 text-xs text-slate-500">{t('referralD')}</div>
        {ref ? (
          <div className="mt-3 flex items-center gap-2 rounded-xl bg-sky-soft/60 p-2.5">
            <span className="min-w-0 flex-1 truncate font-mono text-xs">{ref}</span>
            <CopyButton value={ref} />
          </div>
        ) : (
          <button type="button" onClick={() => setRef(`https://blago.cx/?ref=${(order.client?.username || 'demo').toLowerCase()}-${order.id.slice(-5)}`)}
            className="mt-3 h-10 w-full rounded-xl bg-sky-soft text-sm font-semibold text-sky-800 hover:bg-sky-200">{t('generate')}</button>
        )}
      </div>

      <div className="rounded-2xl bg-white p-4 ring-1 ring-slate-100">
        <div className="font-semibold">{t('leaveReview')}</div>
        {order.review ? (
          <div className="mt-2 text-sm font-medium text-leaf-deep">{t('thanksReview')}</div>
        ) : (
          <>
            <div className="mt-2 flex gap-1">
              {[1, 2, 3, 4, 5].map((n) => (
                <button key={n} type="button" onClick={() => setStars(n)}>
                  <Star size={26} className={n <= stars ? 'text-amber-400' : 'text-slate-200'} fill="currentColor" />
                </button>
              ))}
            </div>
            <textarea value={text} onChange={(e) => setText(e.target.value)} rows={2} placeholder={t('reviewPh')}
              className="mt-2 w-full rounded-xl border border-slate-200 p-3 text-sm outline-none focus:border-sky-400 focus:ring-4 focus:ring-sky-100" />
            <button type="button" onClick={() => actions.review(order.id, { stars, text })}
              className="mt-2 h-10 w-full rounded-xl bg-slate-900 text-sm font-semibold text-white hover:bg-slate-800">{t('sendReview')}</button>
          </>
        )}
      </div>

      <MainAction onClick={onNew} icon={RefreshCw}>{t('newOrder')}</MainAction>
    </div>
  )
}

function Ended({ icon: Icon, title, text, onNew }) {
  const { t } = useT()
  return (
    <div className="space-y-4">
      <div className="rounded-2xl bg-slate-50 p-6 text-center ring-1 ring-slate-100">
        <Icon size={40} className="mx-auto text-slate-400" />
        <div className="mt-3 text-lg font-bold">{t(title)}</div>
        {text && <div className="mt-1 text-sm text-slate-500">{t(text)}</div>}
      </div>
      <MainAction onClick={onNew} icon={RefreshCw}>{t('newOrder')}</MainAction>
    </div>
  )
}
