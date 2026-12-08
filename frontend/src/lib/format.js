/**
 * Format integer paise in ₹ with Indian digit grouping (e.g. ₹1,25,000.50).
 */
export function formatINR(paise) {
  if (paise === null || paise === undefined || Number.isNaN(Number(paise))) return '₹0.00'
  const num = Math.round(Number(paise))
  const neg = num < 0
  const abs = Math.abs(num)
  const rupees = Math.floor(abs / 100)
  const dec = String(abs % 100).padStart(2, '0')
  const s = String(rupees)
  let grouped = s
  if (s.length > 3) {
    const last3 = s.slice(-3)
    let rest = s.slice(0, -3)
    const parts = []
    while (rest.length > 2) {
      parts.unshift(rest.slice(-2))
      rest = rest.slice(0, -2)
    }
    if (rest) parts.unshift(rest)
    grouped = parts.join(',') + ',' + last3
  }
  return `${neg ? '-' : ''}₹${grouped}.${dec}`
}

export function formatRupeesCompact(paise) {
  const r = Number(paise || 0) / 100
  if (Math.abs(r) >= 100000) return `₹${(r / 100000).toFixed(2)}L`
  if (Math.abs(r) >= 1000) return `₹${(r / 1000).toFixed(1)}k`
  return `₹${r.toFixed(0)}`
}
