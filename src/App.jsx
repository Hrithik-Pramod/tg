import { useEffect, useState } from 'react'
import {
  Globe, Send, Headphones, RotateCcw, Clock, ShieldCheck, Percent, HeartHandshake, MoreHorizontal, X,
  FileSignature, CreditCard, Wallet, Smile, ExternalLink, BadgeCheck, MousePointerClick, Fingerprint,
} from 'lucide-react'
import { LangContext, useT, curName, curSub } from './i18n'
import { KEYS, useStored, useSettings, resetDemo, actions, getSettings, initBackend, isApiMode, tg } from './store'
import { CURRENCIES, TIERS, byCode } from './data'
import { ViewContext, Logo, CurrencyIcon, DemoBadge } from './components/ui'
import ExchangeFlow, { fmtAmount } from './components/ExchangeFlow'
import OperatorPanel from './components/Operator'

const TG_USER = { id: 584920113, first_name: { ru: 'Алексей', en: 'Alex' }, username: 'alex_demo', language_code: 'ru' }

// Simulated background processing: payouts confirm on-chain, optional operator autopilot.
function useBackgroundProcessor() {
  useEffect(() => {
    const id = setInterval(() => {
      if (isApiMode()) return // the server does this when it is present
      let orders
      try { orders = JSON.parse(localStorage.getItem(KEYS.orders) || '[]') } catch { return }
      const settings = getSettings()
      const now = Date.now()
      for (const o of orders) {
        if (o.status === 'payout_sent' && now - o.payoutAt > 5000) actions.complete(o.id)
        if (!settings.autopilot) continue
        if (o.status === 'checking' && !o.paymentReceivedAt && o.paidClaimedAt && now - o.paidClaimedAt > 3000) actions.paymentReceived(o.id)
        if (o.status === 'checking' && o.paymentReceivedAt && o.aml?.level !== 'high' && now - o.paymentReceivedAt > 4500) actions.approve(o.id)
      }
    }, 1000)
    return () => clearInterval(id)
  }, [])
}

const MODES = [
  { id: 'web', icon: Globe, label: 'modeWeb' },
  { id: 'tg', icon: Send, label: 'modeTg' },
  { id: 'operator', icon: Headphones, label: 'modeOp' },
]

export default function App() {
  const tgLang = tg?.initDataUnsafe?.user?.language_code?.startsWith('en') ? 'en' : 'ru'
  const [lang, setLangStored] = useStored(KEYS.lang, tg ? tgLang : 'ru')
  useEffect(() => { initBackend(); if (tg) { tg.ready(); tg.expand() } }, [])
  if (tg) {
    // Opened inside real Telegram: full-screen Mini App, native MainButton, real user from initData.
    return (
      <LangContext.Provider value={{ lang, setLang: setLangStored }}>
        <NativeMiniApp />
      </LangContext.Provider>
    )
  }
  return <DemoApp lang={lang} setLangStored={setLangStored} />
}

function NativeMiniApp() {
  const { t } = useT()
  const u = tg.initDataUnsafe?.user || {}
  const user = { id: u.id, first_name: u.first_name || '', username: u.username || '', language_code: u.language_code }
  useBackgroundProcessor()
  return (
    <div className="min-h-screen bg-white">
      <div className="bg-gradient-to-b from-sky-soft to-white px-4 pb-3 pt-4">
        <div className="flex items-center gap-3">
          <div className="grid h-11 w-11 place-items-center rounded-full bg-gradient-to-br from-sky-400 to-[#2AABEE] text-lg font-bold text-white">{(user.first_name || '?')[0]}</div>
          <div className="min-w-0 flex-1">
            <div className="font-bold">{t('tgGreeting', { name: user.first_name })}</div>
            <div className="text-xs text-slate-500">{t('tgSub')}</div>
          </div>
          <LangToggle />
        </div>
        <div className="mt-2 flex items-center gap-2"><Logo size={22} sub={false} /><DemoBadge /></div>
      </div>
      <div className="px-4 pb-8 pt-2">
        <ViewContext.Provider value={{ mode: 'tg', native: true }}>
          <ExchangeFlow tgUser={user.username ? user : { ...user, username: '' }} />
        </ViewContext.Provider>
      </div>
    </div>
  )
}

function DemoApp({ lang, setLangStored }) {
  const initial = ['web', 'tg', 'operator'].includes(location.hash.slice(1)) ? location.hash.slice(1) : null
  const [storedMode, setMode] = useState(initial || localStorage.getItem(KEYS.mode)?.replace(/"/g, '') || 'web')
  const mode = storedMode
  useBackgroundProcessor()

  useEffect(() => {
    localStorage.setItem(KEYS.mode, JSON.stringify(mode))
    history.replaceState(null, '', '#' + mode)
    document.documentElement.lang = lang
  }, [mode, lang])

  return (
    <LangContext.Provider value={{ lang, setLang: setLangStored }}>
      <div className="min-h-screen">
        <DemoBar mode={mode} setMode={setMode} />
        {mode === 'web' && <ViewContext.Provider value={{ mode: 'web' }}><WebView /></ViewContext.Provider>}
        {mode === 'tg' && <TelegramView />}
        {mode === 'operator' && <OperatorPanel />}
      </div>
    </LangContext.Provider>
  )
}

function LangToggle({ dark = false }) {
  const { lang, setLang } = useT()
  return (
    <div className={`flex rounded-lg p-0.5 text-xs font-bold ${dark ? 'bg-white/10' : 'bg-slate-100'}`}>
      {['ru', 'en'].map((l) => (
        <button key={l} onClick={() => setLang(l)}
          className={`rounded-md px-2 py-1 transition ${lang === l ? (dark ? 'bg-white text-slate-900' : 'bg-white text-slate-900 shadow-sm') : dark ? 'text-white/60 hover:text-white' : 'text-slate-500'}`}>
          {l.toUpperCase()}
        </button>
      ))}
    </div>
  )
}

function DemoBar({ mode, setMode }) {
  const { t } = useT()
  return (
    <div className="sticky top-0 z-40 bg-slate-900 text-white">
      <div className="mx-auto flex max-w-7xl items-center gap-2 px-3 py-1.5 sm:px-6">
        <span className="hidden rounded bg-amber-400 px-1.5 py-0.5 text-[10px] font-black tracking-wider text-slate-900 sm:inline">DEMO</span>
        <div className="no-scrollbar flex flex-1 gap-1 overflow-x-auto">
          {MODES.map((m) => (
            <button key={m.id} onClick={() => setMode(m.id)}
              className={`flex shrink-0 items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-semibold transition ${mode === m.id ? 'bg-white text-slate-900' : 'text-white/70 hover:bg-white/10 hover:text-white'}`}>
              <m.icon size={14} />{t(m.label)}
            </button>
          ))}
        </div>
        {mode !== 'operator' && (
          <a href="#operator" target="_blank" rel="noreferrer" title={t('openWindow')}
            className="hidden items-center gap-1 rounded-md px-2 py-1.5 text-xs text-white/60 hover:bg-white/10 hover:text-white md:flex">
            <ExternalLink size={13} />{t('modeOp')}
          </a>
        )}
        <LangToggle dark />
        <button onClick={() => { if (confirmReset()) resetDemo() }} title={t('reset')}
          className="flex items-center gap-1 rounded-md px-2 py-1.5 text-xs text-white/60 hover:bg-white/10 hover:text-white">
          <RotateCcw size={13} /><span className="hidden lg:inline">{t('reset')}</span>
        </button>
      </div>
    </div>
  )
}

// Reset without a blocking browser dialog: second click within 3s confirms.
let resetArmed = 0
function confirmReset() {
  const now = Date.now()
  if (now - resetArmed < 3000) { resetArmed = 0; return true }
  resetArmed = now
  const el = document.createElement('div')
  el.textContent = '↺ Click again to reset demo data'
  el.className = 'fixed left-1/2 top-12 z-50 -translate-x-1/2 rounded-lg bg-slate-900 px-3 py-2 text-xs font-semibold text-white shadow-lg'
  document.body.appendChild(el)
  setTimeout(() => el.remove(), 2500)
  return false
}

// ---------------------------------------------------------------------------
function WebView() {
  const { t, fmt, lang } = useT()
  const [settings] = useSettings()
  const steps = [
    ['stepCreate', 'stepCreateD', FileSignature],
    ['stepPay', 'stepPayD', CreditCard],
    ['stepReceive', 'stepReceiveD', Wallet],
    ['stepSmile', 'stepSmileD', Smile],
  ]
  return (
    <>
      <header className="sticky top-[40px] z-30 border-b border-sky-100 bg-white/85 backdrop-blur">
        <div className="mx-auto flex max-w-7xl items-center gap-4 px-4 py-3 sm:px-6">
          <Logo size={38} />
          <DemoBadge />
          <nav className="ml-6 hidden gap-6 text-sm font-medium text-slate-600 lg:flex">
            {['navExchange', 'navReserves', 'navRules', 'navContacts'].map((k) => <a key={k} href={k === 'navReserves' ? '#web' : '#web'} className="hover:text-leaf-deep">{t(k)}</a>)}
          </nav>
          <div className="ml-auto flex items-center gap-2">
            <span className="hidden items-center gap-1.5 rounded-full bg-leaf-soft px-3 py-1.5 text-xs font-semibold text-leaf-deep sm:flex"><Clock size={13} />24/7</span>
            <a className="hidden items-center gap-1.5 rounded-full bg-[#2AABEE] px-3 py-1.5 text-xs font-semibold text-white sm:flex" href="#tg"><Send size={13} />@blagocx</a>
            <LangToggle />
          </div>
        </div>
      </header>

      <section className="relative overflow-hidden bg-gradient-to-b from-sky-soft via-[#F0F9FF] to-slate-50">
        <div className="pointer-events-none absolute -left-24 -top-24 h-96 w-96 rounded-full bg-sky-brand/40 blur-3xl" />
        <div className="pointer-events-none absolute -right-20 top-40 h-80 w-80 rounded-full bg-lime-200/50 blur-3xl" />
        <div className="relative mx-auto grid max-w-7xl grid-cols-1 gap-8 px-4 py-8 sm:px-6 lg:grid-cols-[minmax(0,1fr)_520px] lg:py-14">
          <div className="flex min-w-0 flex-col justify-start lg:pt-16">
            <div className="mb-4 inline-flex w-fit items-center gap-2 rounded-full bg-white/80 px-3 py-1.5 text-xs font-semibold text-sky-800 ring-1 ring-sky-200">
              <HeartHandshake size={14} className="text-leaf" />blago.cx
            </div>
            <h1 className="text-4xl font-extrabold leading-[1.05] tracking-tight text-slate-900 sm:text-5xl lg:text-6xl">
              {t('tagline')}<span className="text-leaf">.</span>
            </h1>
            <p className="mt-4 max-w-lg text-lg text-slate-600">{t('taglineSub')}</p>
            <div className="mt-8 grid max-w-xl grid-cols-2 gap-3 sm:grid-cols-4">
              {steps.map(([k, dk, Icon], i) => (
                <div key={k} className="rounded-2xl bg-white/80 p-3 ring-1 ring-sky-100 backdrop-blur">
                  <div className="flex items-center gap-2">
                    <div className="grid h-8 w-8 place-items-center rounded-xl bg-leaf-soft text-leaf-deep"><Icon size={16} /></div>
                    <span className="text-xs font-bold text-slate-300">0{i + 1}</span>
                  </div>
                  <div className="mt-2 font-bold">{t(k)}</div>
                  <div className="text-xs text-slate-500">{t(dk)}</div>
                </div>
              ))}
            </div>
            <div className="mt-6 flex flex-wrap gap-4 text-sm text-slate-600">
              <span className="flex items-center gap-1.5"><ShieldCheck size={16} className="text-leaf" />AML / KYC</span>
              <span className="flex items-center gap-1.5"><Clock size={16} className="text-leaf" />24/7</span>
              <span className="flex items-center gap-1.5"><Percent size={16} className="text-leaf" />{t('discounts')}</span>
            </div>
          </div>

          <div id="exchange" className="min-w-0 rounded-3xl bg-white p-4 shadow-card ring-1 ring-sky-100 sm:p-6">
            <ExchangeFlow />
          </div>
        </div>
      </section>

      <section className="mx-auto grid max-w-7xl grid-cols-1 gap-5 px-4 py-10 sm:px-6 lg:grid-cols-[minmax(0,1fr)_380px]">
        <div className="rounded-3xl bg-white p-5 shadow-card ring-1 ring-slate-100">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-xl font-bold">{t('reserves')}</h2>
            <span className="text-xs text-slate-400">{t('demoRates')}</span>
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            {CURRENCIES.map((c) => (
              <div key={c.code} className="flex items-center gap-3 rounded-2xl bg-slate-50 p-3">
                <CurrencyIcon c={c} size={36} />
                <div className="min-w-0 flex-1">
                  <div className="text-sm font-semibold">{curName(c, lang)} <span className="text-xs font-normal text-slate-400">{curSub(c, lang)}</span></div>
                  <div className="font-mono text-[11px] text-slate-400">{c.code}</div>
                </div>
                <div className="text-right text-sm font-bold tabular-nums">{fmtAmount(fmt, settings.reserves[c.code], c)}</div>
              </div>
            ))}
          </div>
        </div>
        <div className="rounded-3xl bg-gradient-to-br from-leaf-soft to-white p-5 shadow-card ring-1 ring-lime-200">
          <h2 className="text-xl font-bold">{t('discounts')}</h2>
          <div className="mt-4 space-y-2.5">
            {TIERS.map((tr, i) => (
              <div key={tr.id} className="flex items-center gap-3 rounded-2xl bg-white p-3 ring-1 ring-lime-100">
                <div className={`grid h-10 w-10 place-items-center rounded-xl font-black ${i === 2 ? 'bg-amber-100 text-amber-700' : i === 1 ? 'bg-slate-100 text-slate-600' : 'bg-sky-soft text-sky-700'}`}>{i + 1}</div>
                <div className="flex-1">
                  <div className="font-semibold">{t(['tierStandard', 'tierSilver', 'tierVip'][i])}</div>
                  <div className="text-xs text-slate-500">{i === 0 ? '< $1 000' : i === 1 ? '$1 000 – $4 999' : '$5 000+'}</div>
                </div>
                <div className="font-bold text-leaf-deep">{tr.bonus ? `+${tr.bonus}%` : '—'}</div>
              </div>
            ))}
          </div>
        </div>
      </section>

      <footer className="border-t border-slate-200 bg-white">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-4 px-4 py-6 text-xs text-slate-500 sm:px-6">
          <Logo size={28} sub={false} />
          <span>Telegram: @blagocx · blago.cx</span>
          <span className="w-full rounded-lg bg-amber-50 px-3 py-2 text-amber-800 ring-1 ring-amber-200 sm:ml-auto sm:w-auto">{t('demoFooter')}</span>
        </div>
      </footer>
    </>
  )
}

// ---------------------------------------------------------------------------
function TelegramView() {
  const { t, lang } = useT()
  const [slot, setSlot] = useState(null)
  const user = { ...TG_USER, first_name: TG_USER.first_name[lang] }
  return (
    <div className="relative min-h-[calc(100vh-40px)] bg-gradient-to-br from-sky-soft via-white to-lime-50 py-6">
      <div className="mx-auto flex max-w-6xl flex-col items-center justify-center gap-8 px-4 lg:flex-row lg:items-start">
        {/* phone */}
        <div className="w-full max-w-[400px] overflow-hidden rounded-[2.6rem] border-[10px] border-slate-900 bg-slate-900 shadow-2xl">
          <div className="flex h-[min(820px,calc(100vh-110px))] min-h-[600px] flex-col overflow-hidden rounded-[2rem] bg-[#F1F5F9]">
            {/* status bar */}
            <div className="flex items-center justify-between bg-white px-6 pt-2 text-[11px] font-semibold text-slate-900">
              <span>9:41</span><span className="h-5 w-24 rounded-full bg-slate-900" /><span>5G ▮▮▮</span>
            </div>
            {/* Telegram WebApp header */}
            <div className="flex items-center gap-2 border-b border-slate-200 bg-white px-3 py-2.5">
              <button className="flex items-center gap-1 text-[15px] text-[#2AABEE]"><X size={18} />{t('tgClose')}</button>
              <div className="flex-1 text-center leading-tight">
                <div className="flex items-center justify-center gap-1 text-[15px] font-semibold">БЛАГООБМЕН <BadgeCheck size={14} className="text-[#2AABEE]" fill="#E0F2FE" /></div>
                <div className="text-[11px] text-slate-400">{t('miniApp')}</div>
              </div>
              <MoreHorizontal size={22} className="text-[#2AABEE]" />
            </div>
            {/* content */}
            <div className="no-scrollbar flex-1 overflow-y-auto bg-white">
              <div className="bg-gradient-to-b from-sky-soft to-white px-4 pb-3 pt-4">
                <div className="flex items-center gap-3">
                  <div className="grid h-11 w-11 place-items-center rounded-full bg-gradient-to-br from-sky-400 to-[#2AABEE] text-lg font-bold text-white">{user.first_name[0]}</div>
                  <div className="min-w-0 flex-1">
                    <div className="font-bold">{t('tgGreeting', { name: user.first_name })}</div>
                    <div className="text-xs text-slate-500">{t('tgSub')}</div>
                  </div>
                  <Logo size={30} withText={false} />
                </div>
                <div className="mt-2 inline-flex items-center gap-1 rounded-full bg-white/80 px-2 py-0.5 text-[10px] font-semibold text-sky-700 ring-1 ring-sky-100">
                  <Fingerprint size={11} />{t('tgVerified')} · id {user.id}
                </div>
              </div>
              <div className="px-4 pb-6 pt-2">
                <ViewContext.Provider value={{ mode: 'tg', mainSlot: slot }}>
                  <ExchangeFlow tgUser={user} />
                </ViewContext.Provider>
              </div>
            </div>
            {/* Telegram MainButton slot */}
            <div ref={setSlot} className="shrink-0 bg-white empty:hidden" />
            <div className="flex h-5 shrink-0 items-center justify-center bg-white"><span className="h-1 w-32 rounded-full bg-slate-900" /></div>
          </div>
        </div>

        {/* explainer for the pitch */}
        <div className="w-full max-w-sm space-y-3 lg:pt-10">
          <div className="flex items-center gap-2 text-sm font-bold"><Send size={16} className="text-[#2AABEE]" />Telegram Mini App <DemoBadge /></div>
          {[
            [Fingerprint, 'initData', lang === 'ru' ? 'Клиент авторизован через Telegram — без регистрации и паролей. Контакт @username подставляется автоматически.' : 'Client is signed in through Telegram — no sign-up or passwords. The @username contact is pre-filled.'],
            [MousePointerClick, 'MainButton', lang === 'ru' ? 'Главное действие — нативная кнопка Telegram внизу экрана, удобно большим пальцем.' : 'The primary action is Telegram’s native bottom button — thumb-friendly.'],
            [Headphones, lang === 'ru' ? 'Единая очередь' : 'One queue', lang === 'ru' ? 'Заявки с сайта и из Telegram попадают в одну панель оператора в реальном времени.' : 'Orders from the website and Telegram land in the same operator panel in real time.'],
          ].map(([Icon, title, text]) => (
            <div key={title} className="flex gap-3 rounded-2xl bg-white/80 p-3.5 ring-1 ring-sky-100">
              <div className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-sky-soft text-sky-700"><Icon size={18} /></div>
              <div><div className="text-sm font-semibold">{title}</div><div className="text-xs text-slate-500">{text}</div></div>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
