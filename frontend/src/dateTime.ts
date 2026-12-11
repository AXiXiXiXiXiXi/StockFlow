export const storeTimeZone = 'Asia/Shanghai'

export function dateParam(value: unknown) {
  if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return ''
  const date = new Date(value)
  return !Number.isNaN(+date) && date.toISOString().startsWith(value) ? value : ''
}

const minuteFormat = new Intl.DateTimeFormat('sv-SE', {
  timeZone: storeTimeZone,
  year: 'numeric', month: '2-digit', day: '2-digit',
  hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
})

export function formatDateTime(timestamp?: string | null) {
  if (!timestamp) return '—'
  const date = new Date(timestamp)
  return Number.isNaN(date.getTime()) ? '—' : minuteFormat.format(date)
}
