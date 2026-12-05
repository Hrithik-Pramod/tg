import { useEffect, useMemo, useRef, useState } from 'react'
import {
  Activity, AlertTriangle, BadgeCheck, Bell, CheckCircle2, Clock, Code2, Download, Globe, Headphones, Send,
  ShieldAlert, ShieldCheck, SlidersHorizontal, Star, TrendingUp, Wallet, XCircle, Zap, Bot,
} from 'lucide-react'
import { CURRENCIES, byCode, baseRate, limitsFor, LOCK_MINUTES, DEFAULT_SETTINGS } from '../data'
import { useT, curName } from '../i18n'
import { useOrders, useSettings, useNow, actions } from '../store'
import { CurrencyIcon, CopyButton, Modal, DemoBadge } from './ui'
import { fmtAmount, fmtRate, isExpired } from './ExchangeFlow'

const STATUS_STYLE = {
  awaiting_payment: 'bg-amber-50 text-amber-700 ring-amber-200',
  checking: 'bg-sky-50 text-sky-700 ring-sky-200',
  payout_sent: 'bg-indigo-50 text-indigo-700 ring-indigo-200',
  completed: 'bg-leaf-soft text-leaf-deep ring-lime-300',
  flagged: 'bg-rose-50 text-rose-700 ring-rose-200',
  expired: 'bg-slate-100 text-slate-500 ring-slate-200',
  cancelled: 'bg-slate-100 text-slate-500 ring-slate-200',
}

// ---- BestChange export -------------------------------------------------------
export function buildBestChangeXML(settings, now) {
  const num = (n, dp) => Number(n.toFixed(dp)).toString()
  const items = []
  for (const f of CURRENCIES) for (const to of CURRENCIES) {
    if (f.code === to.code) continue
    if (f.unit === 'RUB' && to.unit === 'RUB') continue // RUB→RUB directions are not listed
    const rate = baseRate(f.code, to.code, settings, now)
    // BestChange convention: one side is 1, the other is the rate (keep numbers >= 1)
    const [inV, outV] = rate >= 1 ? [1, rate] : [1 / rate, 1]
    const lim = limitsFor(f.code, to.code, settings, now)
    const dpIn = f.dp > 2 ? 8 : 4, dpOut = to.dp > 2 ? 8 : 4
    const lines = [
      `    <from>${f.code}</from>`,
      `    <to>${to.code}</to>`,
      `    <in>${num(inV, dpIn)}</in>`,
      `    <out>${num(outV, dpOut)}</out>`,
      `    <amount>${num(settings.reserves[to.code] || 0, to.dp > 2 ? 4 : 2)}</amount>`,
      `    <minamount>${num(lim.min, f.dp)} ${f.unit}</minamount>`,
      `    <maxamount>${num(lim.max, f.dp)} ${f.unit}</maxamount>`,
    ]
    const cash = [f, to].find((c) => c.type === 'cash')
    if (cash) lines.push('    <city>MSK,DUBAI</city>')
    if (to.type !== 'crypto' && to.type !== 'cash') lines.push('    <param>manual</param>')
    items.push(`  <item>\n${lines.join('\n')}\n  </item>`)
  }
  return `<?xml version="1.0" encoding="UTF-8"?>\n<!-- blago.cx demo export · generated ${new Date(now).toISOString()} · DEMO DATA -->\n<rates>\n${items.join('\n')}\n</rates>\n`
}

function highlightXML(xml) {
  return xml.split('\n').map((line, i) => {
    const html = line
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/(&lt;!--.*--&gt;)/g, '<span class="text-slate-500">$1</span>')
      .replace(/(&lt;\/?)([a-z?]+)(.*?)(\??&gt;)/g, '<span class="text-sky-400">$1$2</span><span class="text-amber-300">$3</span><span class="text-sky-400">$4</span>')
    return <div key={i} dangerouslySetInnerHTML={{ __html: html || '&nbsp;' }} />
  })
}

function XmlModal({ open, onClose }) {
  const { t } = useT()
  const [settings] = useSettings()
  const now = useNow(3000)
  const xml = useMemo(() => buildBestChangeXML(settings, now), [settings, now])
  const count = (xml.match(/<item>/g) || []).length
  const download = () => {
    const url = URL.createObjectURL(new Blob([xml], { type: 'application/xml' }))
    const a = document.createElement('a'); a.href = url; a.download = 'bestchange-rates.xml'; a.click(); URL.revokeObjectURL(url)
  }
  return (
    <Modal open={open} onClose={onClose} wide title={<span className="flex items-center gap-2"><Code2 size={18} className="text-leaf" />{t('opXmlTitle')}<DemoBadge /></span>}>
      <div className="space-y-3 p-5">
        <div className="flex flex-wrap items-center gap-2 text-sm text-slate-600">
          <span className="font-mono rounded-md bg-slate-100 px-2 py-1 text-xs">GET https://blago.cx/export/bestchange.xml</span>
          <span className="inline-flex items-center gap-1 text-xs text-leaf-deep"><span className="h-2 w-2 animate-pulse rounded-full bg-leaf" />{count} items · live</span>
          <div className="ml-auto flex gap-2">
            <CopyButton value={xml} />
            <button onClick={download} className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-2.5 py-1.5 text-xs font-semibold text-white"><Download size={14} />{t('download')}</button>
          </div>
        </div>
        <p className="text-xs text-slate-500">{t('opXmlD')}</p>
        <pre className="max-h-[55vh] overflow-auto rounded-xl bg-slate-900 p-4 font-mono text-[12px] leading-5 text-slate-100">{highlightXML(xml)}</pre>
      </div>
    </Modal>
  )
}

// ---- Panel --------------------------------------------------------------------
export default function OperatorPanel() {
  const { t, fmt, lang, d } = useT()
  const orders = useOrders()
  const [settings, setSettings] = useSettings()
  const now = useNow(1000)
  const [xmlOpen, setXmlOpen] = useState(false)
  const [toast, setToast] = useState(null)
  const [filter, setFilter] = useState('active')
  const seen = useRef(null)

  // toast on new orders
  useEffect(() => {
    const ids = new Set(orders.map((o) => o.id))
    if (seen.current) {
      const fresh = orders.find((o) => !seen.current.has(o.id))
      if (fresh) { setToast(fresh); setTimeout(() => setToast(null), 4500) }
    }
    seen.current = ids
  }, [orders])

  const statusOf = (o) => (isExpired(o, now) ? 'expired' : o.status)
  const today = orders.filter((o) => new Date(o.createdAt).toDateString() === new Date().toDateString())
  const volume = orders.filter((o) => ['payout_sent', 'completed'].includes(o.status)).reduce((s, o) => s + (o.usd || 0), 0)
  const pending = orders.filter((o) => ['awaiting_payment', 'checking', 'flagged', 'payout_sent'].includes(statusOf(o))).length
  const done = orders.filter((o) => o.status === 'completed').length

  const list = orders.filter((o) => {
    const s = statusOf(o)
    if (filter === 'active') return !['completed', 'cancelled', 'expired'].includes(s)
    if (filter === 'done') return ['completed', 'cancelled', 'expired'].includes(s)
    return true
  })

  const setReserve = (code, v) => setSettings({ ...settings, reserves: { ...settings.reserves, [code]: Math.max(0, parseFloat(v) || 0) } })

  return (
    <div className="mx-auto max-w-7xl px-4 py-5 sm:px-6">
      {toast && (
        <div className="fixed right-4 top-28 z-40 flex animate-slidein items-center gap-3 rounded-2xl bg-white p-3 pr-4 shadow-xl ring-1 ring-lime-200">
          <div className="grid h-9 w-9 place-items-center rounded-full bg-leaf-soft text-leaf-deep"><Bell size={18} /></div>
          <div className="text-sm">
            <div className="font-semibold">{t('opNewOrder')} #{toast.id}</div>
            <div className="text-xs text-slate-500">{fmtAmount(fmt, toast.amountFrom, byCode[toast.from])} → {byCode[toast.to].unit} · {toast.source === 'tg' ? 'Telegram' : 'Web'}</div>
          </div>
        </div>
      )}

      <div className="mb-5 flex flex-wrap items-center gap-3">
        <div className="grid h-10 w-10 place-items-center rounded-xl bg-slate-900 text-white"><Headphones size={20} /></div>
        <div>
          <div className="text-lg font-bold">{t('opTitle')} · БЛАГООБМЕН</div>
          <div className="flex items-center gap-1.5 text-xs text-leaf-deep"><span className="h-2 w-2 animate-pulse rounded-full bg-leaf" />{t('opLive')} 24/7</div>
        </div>
        <div className="ml-auto flex flex-wrap gap-2">
          <button onClick={() => setXmlOpen(true)} className="inline-flex h-10 items-center gap-2 rounded-xl bg-slate-900 px-4 text-sm font-semibold text-white hover:bg-slate-800">
            <Code2 size={16} />{t('opXml')}
          </button>
        </div>
      </div>

      <div className="mb-5 grid grid-cols-2 gap-3 lg:grid-cols-4">
        {[
          [t('opToday'), today.length, Activity, 'text-sky-600 bg-sky-soft'],
          [t('opVolume'), '$' + fmt(volume, 0), TrendingUp, 'text-leaf-deep bg-leaf-soft'],
          [t('opPending'), pending, Clock, 'text-amber-700 bg-amber-50'],
          [t('opDone'), done, CheckCircle2, 'text-emerald-700 bg-emerald-50'],
        ].map(([label, val, Icon, cls]) => (
          <div key={label} className="rounded-2xl bg-white p-4 shadow-card ring-1 ring-slate-100">
            <div className={`mb-2 inline-grid h-8 w-8 place-items-center rounded-lg ${cls}`}><Icon size={16} /></div>
            <div className="text-2xl font-bold tabular-nums">{val}</div>
            <div className="text-xs text-slate-500">{label}</div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-[minmax(0,1fr)_360px]">
        {/* Queue */}
        <section className="min-w-0 rounded-2xl bg-white shadow-card ring-1 ring-slate-100">
          <div className="flex flex-wrap items-center gap-2 border-b border-slate-100 px-4 py-3">
            <div className="font-semibold">{t('opQueue')}</div>
            <div className="ml-auto flex rounded-lg bg-slate-100 p-0.5 text-xs font-semibold">
              {[['active', t('opPending')], ['done', t('opDone')], ['all', 'All']].map(([k, l]) => (
                <button key={k} onClick={() => setFilter(k)} className={`rounded-md px-2.5 py-1 ${filter === k ? 'bg-white shadow-sm' : 'text-slate-500'}`}>{l}</button>
              ))}
            </div>
          </div>
          {list.length === 0 ? (
            <div className="p-10 text-center text-sm text-slate-500">
              <Bot size={36} className="mx-auto mb-2 text-slate-300" />{t('opEmpty')}
            </div>
          ) : (
            <ul className="divide-y divide-slate-100">
              {list.map((o) => <OrderRow key={o.id} o={o} status={statusOf(o)} now={now} fresh={now - o.createdAt < 4000} />)}
            </ul>
          )}
        </section>

        {/* Controls */}
        <aside className="space-y-5">
          <section className="rounded-2xl bg-white p-4 shadow-card ring-1 ring-slate-100">
            <div className="mb-3 flex items-center gap-2 font-semibold"><SlidersHorizontal size={17} className="text-leaf" />{t('opRates')}</div>
            <div className="flex items-center justify-between text-sm">
              <span className="text-slate-600">{t('opMarkup')}</span>
              <span className="rounded-md bg-leaf-soft px-2 py-0.5 font-mono font-bold text-leaf-deep">{settings.markup.toFixed(2)}%</span>
            </div>
            <input type="range" min="0" max="5" step="0.05" value={settings.markup}
              onChange={(e) => setSettings({ ...settings, markup: parseFloat(e.target.value) })} className="mt-2 w-full" />
            <div className="flex justify-between text-[10px] text-slate-400"><span>0%</span><span>2.5%</span><span>5%</span></div>

            <div className="mt-4 text-xs font-semibold uppercase tracking-wide text-slate-500">{t('opCurrentRates')}</div>
            <div className="mt-2 space-y-1 text-[12px]">
              {[['USDTTRC20', 'SBERRUB'], ['SBERRUB', 'USDTTRC20'], ['BTC', 'USDTTRC20'], ['GRAM', 'USDTTRC20'], ['USDTTRC20', 'CASHUSD']].map(([a, b]) => (
                <div key={a + b} className="flex justify-between gap-2 rounded-lg bg-slate-50 px-2 py-1.5">
                  <span className="font-mono text-slate-500">{a}→{b}</span>
                  <b className="tabular-nums">{fmtRate(fmt, baseRate(a, b, settings, now), byCode[a], byCode[b])}</b>
                </div>
              ))}
            </div>

            <label className="mt-4 flex cursor-pointer items-start gap-3 rounded-xl bg-sky-soft/50 p-3 ring-1 ring-sky-100">
              <input type="checkbox" checked={settings.autopilot} onChange={(e) => setSettings({ ...settings, autopilot: e.target.checked })} className="mt-0.5 h-4 w-4 accent-[#65A30D]" />
              <span><span className="flex items-center gap-1.5 text-sm font-semibold"><Zap size={14} className="text-leaf" />{t('opAutopilot')}</span><span className="text-xs text-slate-500">{t('opAutopilotD')}</span></span>
            </label>
          </section>

          <section className="rounded-2xl bg-white p-4 shadow-card ring-1 ring-slate-100">
            <div className="mb-3 flex items-center gap-2 font-semibold"><Wallet size={17} className="text-leaf" />{t('opReserves')}</div>
            <div className="space-y-2">
              {CURRENCIES.map((c) => (
                <div key={c.code} className="flex items-center gap-2">
                  <CurrencyIcon c={c} size={24} />
                  <span className="w-24 truncate text-xs font-mono text-slate-500">{c.code}</span>
                  <input type="number" value={settings.reserves[c.code]} onChange={(e) => setReserve(c.code, e.target.value)}
                    className="h-9 min-w-0 flex-1 rounded-lg border border-slate-200 px-2 text-right text-sm tabular-nums outline-none focus:border-sky-400" />
                  <span className="w-10 text-[11px] text-slate-400">{c.unit}</span>
                </div>
              ))}
            </div>
            <button onClick={() => setSettings(DEFAULT_SETTINGS)} className="mt-3 text-xs font-medium text-slate-400 hover:text-slate-700">↺ defaults</button>
          </section>
        </aside>
      </div>

      <XmlModal open={xmlOpen} onClose={() => setXmlOpen(false)} />
    </div>
  )
}

function OrderRow({ o, status, now, fresh }) {
  const { t, fmt, d } = useT()
  const from = byCode[o.from], to = byCode[o.to]
  const req = o.requisites || {}
  const target = req.address || req.card || req.phone || ''
  const left = Math.max(0, o.createdAt + LOCK_MINUTES * 60000 - now)
  const btn = 'inline-flex h-9 items-center gap-1.5 rounded-lg px-3 text-xs font-semibold transition'

  return (
    <li className={`px-4 py-3.5 ${fresh ? 'animate-flash' : ''}`}>
      <div className="flex flex-wrap items-start gap-3">
        <div className="flex -space-x-2 pt-0.5"><CurrencyIcon c={from} size={30} /><CurrencyIcon c={to} size={30} /></div>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-sm font-bold">#{o.id}</span>
            <span className={`rounded-full px-2 py-0.5 text-[11px] font-bold ring-1 ${STATUS_STYLE[status]}`}>{d.statusLabel[status]}</span>
            <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600">
              {o.source === 'tg' ? <Send size={11} /> : <Globe size={11} />}{o.source === 'tg' ? t('srcTg') : t('srcWeb')}
            </span>
            {o.tier !== 'standard' && <span className="rounded-full bg-amber-50 px-2 py-0.5 text-[11px] font-bold text-amber-700 ring-1 ring-amber-200">{o.tier.toUpperCase()} +{o.tierBonus}%</span>}
            {status === 'awaiting_payment' && <span className="font-mono text-[11px] text-slate-400">{String(Math.floor(left / 60000)).padStart(2, '0')}:{String(Math.floor(left / 1000) % 60).padStart(2, '0')}</span>}
          </div>
          <div className="mt-1 text-sm">
            <b>{fmtAmount(fmt, o.amountFrom, from)}</b> <span className="text-slate-400">→</span> <b>{fmtAmount(fmt, o.amountTo, to)}</b>
            <span className="ml-2 text-xs text-slate-400">≈ ${fmt(o.usd || 0, 0)}</span>
          </div>
          <div className="mt-0.5 flex flex-wrap gap-x-3 text-xs text-slate-500">
            <span>{o.contact}</span>
            {target && <span className="font-mono">{target.length > 18 ? target.slice(0, 8) + '…' + target.slice(-6) : target}</span>}
            {req.name && <span>{req.name}</span>}
            <span>{new Date(o.createdAt).toLocaleTimeString()}</span>
          </div>
          <div className="mt-1.5 flex flex-wrap gap-1.5">
            {o.paidClaimedAt && <span className="inline-flex items-center gap-1 rounded-md bg-sky-50 px-1.5 py-0.5 text-[11px] text-sky-700"><BadgeCheck size={12} />{t('opClientPaid')}</span>}
            {o.paymentReceivedAt && <span className="inline-flex items-center gap-1 rounded-md bg-leaf-soft px-1.5 py-0.5 text-[11px] text-leaf-deep"><Wallet size={12} />{t('opPayRecv')}</span>}
            {o.aml && <span className={`inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-[11px] font-semibold ${o.aml.level === 'high' ? 'bg-rose-50 text-rose-700' : 'bg-leaf-soft text-leaf-deep'}`}>
              {o.aml.level === 'high' ? <ShieldAlert size={12} /> : <ShieldCheck size={12} />}AML {o.aml.score}%</span>}
            {o.review && <span className="inline-flex items-center gap-1 rounded-md bg-amber-50 px-1.5 py-0.5 text-[11px] text-amber-700"><Star size={12} fill="currentColor" />{o.review.stars} {o.review.text && `“${o.review.text}”`}</span>}
          </div>
        </div>
        <div className="flex w-full flex-wrap justify-end gap-1.5 sm:w-auto sm:max-w-[260px]">
          {(status === 'awaiting_payment' || (status === 'checking' && !o.paymentReceivedAt)) && (
            <button onClick={() => actions.paymentReceived(o.id)} className={`${btn} bg-sky-soft text-sky-800 hover:bg-sky-200`}><Wallet size={14} />{t('opConfirmPay')}</button>
          )}
          {(status === 'checking' || status === 'awaiting_payment') && (
            <button onClick={() => actions.approve(o.id)} className={`${btn} bg-leaf text-white hover:bg-leaf-dark`}><CheckCircle2 size={14} />{t('opApprove')}</button>
          )}
          {(status === 'checking' || status === 'awaiting_payment') && (
            <button onClick={() => actions.flag(o.id)} className={`${btn} bg-rose-50 text-rose-700 ring-1 ring-rose-200 hover:bg-rose-100`}><AlertTriangle size={14} />{t('opFlag')}</button>
          )}
          {status === 'flagged' && (
            <button onClick={() => actions.unflag(o.id)} className={`${btn} bg-slate-100 text-slate-700 hover:bg-slate-200`}><ShieldCheck size={14} />{t('opUnflag')}</button>
          )}
          {status === 'payout_sent' && (
            <button onClick={() => actions.complete(o.id)} className={`${btn} bg-leaf text-white hover:bg-leaf-dark`}><CheckCircle2 size={14} />{t('opComplete')}</button>
          )}
          {['awaiting_payment', 'flagged'].includes(status) && (
            <button onClick={() => actions.cancel(o.id)} className={`${btn} text-slate-400 hover:text-rose-600`}><XCircle size={14} />{t('opCancel')}</button>
          )}
        </div>
      </div>
    </li>
  )
}
