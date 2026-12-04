import { useEffect, useState } from 'react'
import { apiRequest } from './api.js'

export default function StoryReplies({ storyId, user, replies, onChange, refreshReplies }) {
  const [message, setMessage] = useState('')
  const [parent, setParent] = useState(null)
  const [editing, setEditing] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let cancelled = false
    refreshReplies(storyId).catch(err => {
      if (!cancelled) setError(err.message)
    }).finally(() => {
      if (!cancelled) setLoading(false)
    })
    return () => { cancelled = true }
  }, [storyId, refreshReplies])

  function reset() {
    setMessage('')
    setParent(null)
    setEditing(null)
  }

  async function submit(event) {
    event.preventDefault()
    if (busy || !message.trim()) return
    setBusy(true)
    setError('')
    try {
      const result = await apiRequest(
        editing ? `/replies/${editing}` : `/stories/${storyId}/replies`,
        { method: editing ? 'PATCH' : 'POST', body: JSON.stringify(
          editing ? { message: message.trim() } : { message: message.trim(), parent_reply_id: parent?.id ?? null }
        ) }
      )
      onChange(storyId, previous => editing
        ? previous.map(reply => reply.id === result.id ? result : reply)
        : [...previous.filter(reply => reply.id !== result.id), result])
      reset()
      await refreshReplies(storyId)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  async function remove(reply) {
    if (busy || !window.confirm('Delete this reply?')) return
    setBusy(true)
    setError('')
    try {
      const result = await apiRequest(`/replies/${reply.id}`, { method: 'DELETE' })
      onChange(storyId, previous => previous.map(item => item.id === result.id ? result : item))
      if (editing === reply.id || parent?.id === reply.id) reset()
      await refreshReplies(storyId)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  function renderReply(reply) {
    return <div key={reply.id} className="story-reply">
      <strong>{reply.name}</strong>
      <p>{reply.deleted_at ? '[Deleted]' : reply.message}</p>
      <small>{new Date(reply.created_at).toLocaleString()}</small>
      {!reply.deleted_at && <div>
        {reply.parent_reply_id === null && <button type="button" disabled={busy} onClick={() => {
          reset(); setParent(reply); setError('')
        }}>Reply</button>}
        {reply.user_id === user.id && <>
          <button type="button" disabled={busy} onClick={() => {
            reset(); setEditing(reply.id); setMessage(reply.message); setError('')
          }}>Edit reply</button>
          <button type="button" disabled={busy} onClick={() => remove(reply)}>Delete reply</button>
        </>}
      </div>}
      {reply.parent_reply_id === null && <div className="story-reply-children">
        {replies.filter(child => child.parent_reply_id === reply.id).map(renderReply)}
      </div>}
    </div>
  }

  return <section className="story-replies" aria-label="Story replies">
    <h4>{replies.filter(reply => !reply.deleted_at).length} replies</h4>
    {loading ? <p role="status">Loading replies…</p> : <>
      {replies.filter(reply => reply.parent_reply_id === null).map(renderReply)}
      <form onSubmit={submit}>
        <label htmlFor={`reply-message-${storyId}`}>{editing ? 'Edit your reply' : parent ? `Reply to ${parent.name}` : 'Join the conversation'}</label>
        <textarea id={`reply-message-${storyId}`} value={message} onChange={event => setMessage(event.target.value)} maxLength={500} required disabled={busy} />
        <button type="submit" disabled={busy || !message.trim()}>{editing ? 'Save reply' : 'Post reply'}</button>
        {(editing || parent) && <button type="button" disabled={busy} onClick={reset}>Cancel</button>}
      </form>
    </>}
    {error && <p role="alert">{error}</p>}
  </section>
}
