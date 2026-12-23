const dateTime = new Intl.DateTimeFormat('en-GB', {
  day: 'numeric',
  month: 'short',
  hour: '2-digit',
  minute: '2-digit',
})

export const formatDate = (iso: string) => dateTime.format(new Date(iso))

export const percent = (share: number) => `${Math.round(share * 100)}%`

export const plural = (count: number, one: string, many = `${one}s`) => `${count} ${count === 1 ? one : many}`

export function seconds(ms: number): string {
  return ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`
}

/** A price of half a cent needs more digits than a price of two dollars. */
export const dollars = (amount: number) => `$${amount.toFixed(amount < 0.1 ? 4 : 2)}`

/** The first line of a commit message. */
export const headline = (message: string) => message.split('\n')[0]?.trim() || '(no commit message)'
