/** Exact two-decimal arithmetic for form calculations. Server amounts stay strings. */
export function minorUnits(value: string | undefined): bigint | null {
  const match = /^(\d{1,12})(?:\.(\d{1,2}))?$/.exec(value ?? '')
  if (!match) return null
  return BigInt(match[1]) * 100n + BigInt((match[2] ?? '').padEnd(2, '0'))
}

export function decimalMoney(value: bigint): string {
  const sign = value < 0n ? '-' : ''
  const digits = (value < 0n ? -value : value).toString().padStart(3, '0')
  return sign + digits.slice(0, -2) + '.' + digits.slice(-2)
}

export function invoiceLineMinor(quantity: string, unitPrice: string): bigint {
  const a = minorUnits(quantity)
  const b = minorUnits(unitPrice)
  return a === null || b === null ? 0n : (a * b + 50n) / 100n
}
