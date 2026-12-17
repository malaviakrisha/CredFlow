// ============================================================
// Utility helpers — formatting only, NEVER arithmetic
// Monetary values arrive as strings from backend (Decimal)
// ============================================================

const CURRENCY_SYMBOLS: Record<string, string> = {
  INR: '₹',
  USD: '$',
  EUR: '€',
  GBP: '£',
  AUD: 'A$',
  CAD: 'C$',
}

/**
 * Format a decimal string for display (e.g. "34500.00" → "₹34,500.00")
 * NEVER does arithmetic — display only.
 */
export function formatCurrency(
  value: string | number | null | undefined,
  currency = 'INR',
): string {
  if (value === null || value === undefined || value === '') return '—'
  const num = typeof value === 'string' ? parseFloat(value) : value
  if (isNaN(num)) return '—'

  const symbol = CURRENCY_SYMBOLS[currency] ?? currency + ' '

  // Use Intl for locale-aware number grouping
  const formatted = new Intl.NumberFormat('en-IN', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(num)

  return `${symbol}${formatted}`
}

const DATE_ONLY = /^\d{4}-\d{2}-\d{2}$/
const DAY_MS = 86_400_000

/** Calendar date on this device, not the date of its current UTC instant. */
export function localDateInputValue(now = new Date()): string {
  return [
    String(now.getFullYear()).padStart(4, '0'),
    String(now.getMonth() + 1).padStart(2, '0'),
    String(now.getDate()).padStart(2, '0'),
  ].join('-')
}

/** Date-only values are labels and must not shift in another time zone. */
export function formatDate(iso: string | null | undefined): string {
  if (!iso) return '—'
  const dateOnly = DATE_ONLY.test(iso)
  const d = new Date(iso)
  if (!Number.isFinite(d.getTime())) return '—'
  return d.toLocaleDateString('en-IN', {
    day: '2-digit', month: 'short', year: 'numeric',
    ...(dateOnly ? { timeZone: 'UTC' } : {}),
  })
}

export function formatRelativeDate(iso: string | null | undefined): string {
  if (!iso) return '—'
  const d = new Date(iso)
  if (!Number.isFinite(d.getTime())) return '—'
  const then = DATE_ONLY.test(iso) ? iso : localDateInputValue(d)
  const diffDays = Math.round((Date.parse(then) - Date.parse(localDateInputValue())) / DAY_MS)
  if (diffDays === 0) return 'Today'
  if (diffDays === 1) return 'Tomorrow'
  if (diffDays === -1) return 'Yesterday'
  if (diffDays > 0) return `In ${diffDays} days`
  return `${Math.abs(diffDays)} days ago`
}

/**
 * Truncate long strings with ellipsis
 */
export function truncate(str: string, maxLen = 40): string {
  if (str.length <= maxLen) return str
  return str.slice(0, maxLen - 3) + '...'
}

/**
 * Format file size in human-readable form
 */
export function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

/**
 * Generate a simple idempotency key (client-side)
 */
export function generateIdempotencyKey(): string {
  return `${Date.now()}-${Math.random().toString(36).slice(2, 9)}`
}

