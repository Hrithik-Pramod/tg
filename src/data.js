// All rates, reserves, addresses and card numbers below are DEMO placeholders.
// Nothing here is connected to a real payment system.

export const CURRENCIES = [
  { code: 'USDTTRC20', ru: 'Tether USDT', en: 'Tether USDT', sub: 'TRC-20', type: 'crypto', unit: 'USDT', usd: 1, vol: 0.0003, dp: 2, color: '#26A17B', glyph: '₮', network: 'TRC-20' },
  { code: 'BTC', ru: 'Bitcoin', en: 'Bitcoin', sub: 'BTC', type: 'crypto', unit: 'BTC', usd: 97250, vol: 0.004, dp: 6, color: '#F7931A', glyph: '₿', network: 'Bitcoin' },
  { code: 'GRAM', ru: 'Toncoin', en: 'Toncoin', sub: 'TON', type: 'crypto', unit: 'TON', usd: 5.42, vol: 0.006, dp: 2, color: '#0098EA', glyph: '◆', network: 'TON' },
  { code: 'SBERRUB', ru: 'Сбербанк', en: 'Sberbank', sub: 'RUB', type: 'card', unit: 'RUB', usd: 1 / 97.8, vol: 0.0012, dp: 0, color: '#21A038', glyph: 'С', bank: { ru: 'Сбербанк', en: 'Sberbank' } },
  { code: 'TCSBRUB', ru: 'Т-Банк', en: 'T-Bank (Tinkoff)', sub: 'RUB', type: 'card', unit: 'RUB', usd: 1 / 97.8, vol: 0.0012, dp: 0, color: '#FFDD2D', fg: '#111827', glyph: 'Т', bank: { ru: 'Т-Банк', en: 'T-Bank' } },
  { code: 'SBPRUB', ru: 'СБП', en: 'SBP Fast Transfer', sub: 'RUB', type: 'sbp', unit: 'RUB', usd: 1 / 97.8, vol: 0.0012, dp: 0, color: '#5B57A2', glyph: 'СБП' },
  { code: 'CASHUSD', ru: 'Наличные USD', en: 'Cash USD', sub: { ru: 'Москва / Дубай', en: 'Moscow / Dubai' }, type: 'cash', unit: 'USD', usd: 1, vol: 0, dp: 2, color: '#4D7C0F', glyph: '$' },
]

export const byCode = Object.fromEntries(CURRENCIES.map((c) => [c.code, c]))

export const DEFAULT_SETTINGS = {
  markup: 1.5, // operator margin, %
  autopilot: false,
  reserves: {
    USDTTRC20: 1250000,
    BTC: 18.5,
    GRAM: 240000,
    SBERRUB: 85000000,
    TCSBRUB: 62000000,
    SBPRUB: 40000000,
    CASHUSD: 900000,
  },
}

export const TIERS = [
  { id: 'standard', min: 0, bonus: 0 },
  { id: 'silver', min: 1000, bonus: 0.3 },
  { id: 'vip', min: 5000, bonus: 0.7 },
]

export const MIN_USD = 50
export const MAX_USD = 100000
export const LOCK_MINUTES = 20

// Obvious placeholders: never real addresses or cards.
export const DEPOSIT = {
  USDTTRC20: 'TDEMOxxxxNOTxREALxxxDONOTxSENDxxx',
  BTC: 'bc1qdemo0not0real0address0do0not0send00',
  GRAM: 'UQDEMO_NOT_REAL_TON_ADDRESS_DO_NOT_SEND_000000000',
  SBERRUB: '0000 0000 0000 0000',
  TCSBRUB: '0000 0000 0000 0000',
  SBPRUB: '+7 900 000-00-00',
}

export const SAMPLE_REQUISITES = {
  crypto: {
    USDTTRC20: 'TJ9demoWa11etAddre55ForPitchXyzABC',
    BTC: 'bc1qdemowalletaddressforpitch0000xyz9',
    GRAM: 'UQDemoWalletAddressForThePitchOnly_0123456789abc',
  },
  card: '2202 2000 0000 0000',
  phone: '+7 912 345-67-89',
  name: { ru: 'Иванов Иван Иванович', en: 'Ivan Ivanov' },
}

const SEEDS = { USDTTRC20: 1.1, BTC: 2.7, GRAM: 4.3, SBERRUB: 0.6, TCSBRUB: 0.6, SBPRUB: 0.6, CASHUSD: 0 }

// Mock "live" price in USD; wobbles slightly every 3 seconds so the demo feels live.
export function priceUSD(code, now = Date.now()) {
  const c = byCode[code]
  const t = Math.floor(now / 3000)
  const wobble = Math.sin(t * 0.9 + SEEDS[code] * 3) * 0.6 + Math.sin(t * 0.37 + SEEDS[code]) * 0.4
  return c.usd * (1 + c.vol * wobble)
}

export function tierFor(usd) {
  let tier = TIERS[0]
  for (const t of TIERS) if (usd >= t.min) tier = t
  return tier
}

export function nextTier(usd) {
  return TIERS.find((t) => t.min > usd) || null
}

// Rate = how many units of `to` the client gets for 1 unit of `from`.
export function baseRate(from, to, settings, now) {
  const raw = priceUSD(from, now) / priceUSD(to, now)
  return raw * (1 - settings.markup / 100)
}

export function quote(from, to, amountFrom, settings, now) {
  const usd = amountFrom * priceUSD(from, now)
  const tier = tierFor(usd)
  const rate = baseRate(from, to, settings, now) * (1 + tier.bonus / 100)
  return { usd, tier, rate, amountTo: amountFrom * rate }
}

// Limits use the reference price (no live wobble) so they stay round and stable.
export function limitsFor(from, to, settings) {
  const f = byCode[from]
  const pf = f.usd
  const reserveUSD = (settings.reserves[to] || 0) * byCode[to].usd
  const k = 10 ** Math.min(f.dp, 4)
  return {
    min: Math.ceil((MIN_USD / pf) * k) / k,
    max: Math.floor((Math.min(MAX_USD, reserveUSD) / pf) * k) / k,
  }
}

export function roundTo(n, dp) {
  const f = 10 ** dp
  return Math.round(n * f) / f
}

export function genOrderId() {
  return 'BLG-' + Math.floor(10000 + Math.random() * 89999)
}

export function genTxid(code) {
  const hex = () => Array.from({ length: 64 }, () => '0123456789abcdef'[Math.floor(Math.random() * 16)]).join('')
  const c = byCode[code]
  if (c.type === 'crypto') return hex()
  return 'DEMO-' + Math.random().toString(36).slice(2, 10).toUpperCase()
}

export const VALIDATORS = {
  USDTTRC20: /^T[1-9A-HJ-NP-Za-km-z]{33}$/,
  BTC: /^(bc1[a-z0-9]{25,62}|[13][a-km-zA-HJ-NP-Z1-9]{25,34})$/,
  GRAM: /^(EQ|UQ)[A-Za-z0-9_-]{46}$/,
}

export function validCard(v) {
  const d = v.replace(/\D/g, '')
  return d.length >= 16 && d.length <= 19
}

export function validPhone(v) {
  const d = v.replace(/\D/g, '')
  return d.length >= 11 && d.length <= 13
}
