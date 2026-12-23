import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { CAUSES, CONFIRMABLE } from '../lib/causes'
import type { Cause, ConfirmedCause } from '../lib/types'
import { useApi } from '../lib/useApi'
import { CauseMark, CauseTag } from './CauseTag'
import './ConfirmCause.css'

interface Props {
  groupId: number
  suggested: Cause | null
  confirmed: ConfirmedCause | null
  note: string
}

const isConfirmable = (cause: Cause | null): cause is ConfirmedCause =>
  cause !== null && cause !== 'needs_human'

/** The last word belongs to a person. Only confirmed causes help to explain later failures. */
export function ConfirmCause({ groupId, suggested, confirmed, note }: Props) {
  const api = useApi()
  const queries = useQueryClient()
  const [editing, setEditing] = useState(false)
  const [choice, setChoice] = useState<ConfirmedCause | null>(null)
  const [text, setText] = useState(note)
  const selected = choice ?? confirmed ?? (isConfirmable(suggested) ? suggested : null)

  const save = useMutation({
    mutationFn: (cause: ConfirmedCause) => api.confirm(groupId, cause, text),
    onSuccess: async () => {
      await queries.invalidateQueries()
      setEditing(false)
    },
  })

  if (confirmed && !editing) {
    return (
      <div className="confirmed">
        <p>
          Confirmed as <CauseTag cause={confirmed} />
        </p>
        {note && <p className="confirmed-note">{note}</p>}
        <button type="button" className="quiet" onClick={() => setEditing(true)}>
          Change
        </button>
      </div>
    )
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    if (selected) save.mutate(selected)
  }

  return (
    <form className="confirm" onSubmit={submit}>
      <fieldset>
        <legend>What was it really?</legend>
        {CONFIRMABLE.map((cause) => (
          <label key={cause} className="choice">
            <input
              type="radio"
              name="cause"
              value={cause}
              checked={selected === cause}
              onChange={() => setChoice(cause)}
            />
            <CauseMark cause={cause} />
            {CAUSES[cause].label}
          </label>
        ))}
      </fieldset>
      <label className="note">
        Note for next time (optional)
        <textarea value={text} rows={2} maxLength={1000} onChange={(event) => setText(event.target.value)} />
      </label>
      {save.error && (
        <p role="alert" className="problem">
          Not saved. {save.error.message}
        </p>
      )}
      <button type="submit" disabled={!selected || save.isPending}>
        {selected ? `Confirm ${CAUSES[selected].label.toLowerCase()}` : 'Choose a cause'}
      </button>
    </form>
  )
}
