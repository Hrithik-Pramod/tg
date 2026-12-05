// Tiny localStorage-backed store, synced across views, tabs and windows
// (storage event + BroadcastChannel). No backend.
import { useSyncExternalStore, useEffect, useState } from 'react'
import { DEFAULT_SETTINGS, genTxid } from './data'

export const KEYS = {
  orders: 'blago.demo.orders.v1',
  settings: 'blago.demo.settings.v1',
  lang: 'blago.demo.lang',
  mode: 'blago.demo.mode',
  active: (mode) => `blago.demo.active.${mode}`,
}

const listeners = new Set()
const cache = {}
const bc = typeof BroadcastChannel !== 'undefined' ? new BroadcastChannel('blago-demo') : null
const notify = () => listeners.forEach((l) => l())
if (typeof window !== 'undefined') window.addEventListener('storage', notify)
if (bc) bc.onmessage = notify

function readRaw(key) {
  try { return localStorage.getItem(key) } catch { return null }
}

function getValue(key, fallback) {
  const raw = readRaw(key)
  const c = cache[key]
  if (c && c.raw === raw) return c.val
  let val = fallback
  if (raw != null) { try { val = JSON.parse(raw) } catch { val = fallback } }
  cache[key] = { raw, val }
  return val
}

export function setValue(key, val) {
  const next = typeof val === 'function' ? val(getValue(key, undefined)) : val
  if (next === undefined || next === null) localStorage.removeItem(key)
  else localStorage.setItem(key, JSON.stringify(next))
  notify()
  bc?.postMessage(key)
}

const subscribe = (l) => { listeners.add(l); return () => listeners.delete(l) }

export function useStored(key, fallback) {
  const val = useSyncExternalStore(subscribe, () => getValue(key, fallback))
  return [val, (v) => setValue(key, v)]
}

export function useOrders() {
  return useStored(KEYS.orders, [])[0]
}

export function useSettings() {
  const [s, set] = useStored(KEYS.settings, DEFAULT_SETTINGS)
  return [{ ...DEFAULT_SETTINGS, ...s, reserves: { ...DEFAULT_SETTINGS.reserves, ...(s?.reserves || {}) } }, set]
}

export function getSettings() {
  const s = getValue(KEYS.settings, DEFAULT_SETTINGS)
  return { ...DEFAULT_SETTINGS, ...s, reserves: { ...DEFAULT_SETTINGS.reserves, ...(s?.reserves || {}) } }
}

export function useNow(ms = 1000) {
  const [now, setNow] = useState(Date.now())
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), ms)
    return () => clearInterval(id)
  }, [ms])
  return now
}

// ---- order mutations ----
export function addOrder(order) {
  setValue(KEYS.orders, (list) => [order, ...(list || [])])
}

export function updateOrder(id, patch) {
  setValue(KEYS.orders, (list) =>
    (list || []).map((o) => {
      if (o.id !== id) return o
      const p = typeof patch === 'function' ? patch(o) : patch
      const next = { ...o, ...p }
      if (p.status && p.status !== o.status) next.history = [...(o.history || []), { status: p.status, at: Date.now() }]
      return next
    })
  )
}

export function getOrder(id) {
  return (getValue(KEYS.orders, []) || []).find((o) => o.id === id)
}

export const actions = {
  claimPaid(id) {
    updateOrder(id, (o) => (o.status === 'awaiting_payment' ? { status: 'checking', paidClaimedAt: Date.now() } : { paidClaimedAt: Date.now() }))
  },
  paymentReceived(id) {
    const score = 2 + Math.floor(Math.random() * 6) // low risk 2..7 %
    updateOrder(id, (o) => ({
      status: o.status === 'awaiting_payment' ? 'checking' : o.status,
      paymentReceivedAt: Date.now(),
      aml: { score: o.aml?.score ?? (o.amlDemoScore || score), level: 'low' },
    }))
  },
  approve(id) {
    const o = getOrder(id)
    if (!o) return
    updateOrder(id, {
      status: 'payout_sent',
      payoutAt: Date.now(),
      paymentReceivedAt: o.paymentReceivedAt || Date.now(),
      aml: o.aml && o.aml.level !== 'high' ? o.aml : { score: 4, level: 'low' },
      txid: genTxid(o.to),
    })
  },
  flag(id) {
    updateOrder(id, (o) => ({ status: 'flagged', aml: { score: 78, level: 'high' }, flaggedAt: Date.now(), prevStatus: o.status }))
  },
  unflag(id) {
    updateOrder(id, (o) => ({ status: o.paymentReceivedAt || o.paidClaimedAt ? 'checking' : 'awaiting_payment', aml: { score: 6, level: 'low', reviewed: true } }))
  },
  complete(id) {
    updateOrder(id, { status: 'completed', completedAt: Date.now() })
  },
  cancel(id) {
    updateOrder(id, { status: 'cancelled' })
  },
  review(id, review) {
    updateOrder(id, { review: { ...review, at: Date.now() } })
  },
}

export function resetDemo() {
  Object.keys(localStorage)
    .filter((k) => k.startsWith('blago.demo.') && k !== KEYS.lang && k !== KEYS.mode)
    .forEach((k) => localStorage.removeItem(k))
  notify()
  bc?.postMessage('reset')
}
