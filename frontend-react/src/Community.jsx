import { useCallback, useEffect, useRef, useState } from 'react'
import { apiRequest } from './api.js'
import StoryReplies from './StoryReplies.jsx'
import Login from './Login.jsx'
import { io } from 'socket.io-client'
import CommunityNetwork from './CommunityNetwork.jsx'
import './CommunityNetwork.css'


function Community() {
  const [isFormOpen, setIsFormOpen] = useState(false)
  const [user, setUser] = useState(null)

  const [stories, setStories] = useState([])
  const [isLoadingStories, setIsLoadingStories] = useState(false)
  const [storiesError, setStoriesError] = useState('')
  const [storyText, setStoryText] = useState('')
  const [editingId, setEditingId] = useState(null)
  const [editText, setEditText] = useState('')
  const [isSaving, setIsSaving] = useState(false)
  const [actionError, setActionError] = useState('')
  const [selection, setSelection] = useState(null)
  const [animated, setAnimated] = useState({})
  const [live, setLive] = useState(false)
  const [repliesByStory, setRepliesByStory] = useState({})
  const [replyPulses, setReplyPulses] = useState({})
  const replyCache = useRef(new Set())
  const replyVersions = useRef(new Map())
  const pulseTimers = useRef(new Map())
  const updateReplies = useCallback((id, value) => {
    replyVersions.current.set(id, (replyVersions.current.get(id) || 0) + 1)
    setRepliesByStory(previous => ({ ...previous, [id]: typeof value === 'function' ? value(previous[id] || []) : value }))
  }, [])
  const refreshReplies = useCallback(async id => {
    const version = replyVersions.current.get(id) || 0
    const data = await apiRequest(`/stories/${id}/replies`)
    if (version === (replyVersions.current.get(id) || 0)) updateReplies(id, data)
    else return refreshReplies(id)
  }, [updateReplies])
  useEffect(() => {
    if (!user) return
    for (const story of stories) {
      if (replyCache.current.has(story.id)) continue
      replyCache.current.add(story.id)
      refreshReplies(story.id).catch(() => replyCache.current.delete(story.id))
    }
  }, [user, stories, refreshReplies])
  const seen = useRef(new Set())
  const timers = useRef(new Map())
  const revision = useRef(0)

  function receiveStory(story) {
    if (seen.current.has(story.id)) return
    seen.current.add(story.id)
    revision.current++
    setStories(previous => [story, ...previous.filter(item => item.id !== story.id)])
    setAnimated(previous => ({ ...previous, [story.id]: true }))
    timers.current.set(story.id, setTimeout(() => {
      setAnimated(previous => { const next = { ...previous }; delete next[story.id]; return next })
      timers.current.delete(story.id)
    }, 1600))
  }

  useEffect(() => {
  let cancelled = false

  async function restoreSession() {
    try {
      const currentUser = await apiRequest('/current-user')

      if (!cancelled) {
        setUser(currentUser)
      }
    } catch {
      // Leave the login form visible if the session cannot be restored.
    }
  }

  restoreSession()

  return () => {
    cancelled = true
  }
}, [])

  useEffect(() => {
    if (!user) return
    let cancelled = false
    const socket = io({ autoConnect: false, withCredentials: true })
    async function loadStories() {
      const version = revision.current
      setIsLoadingStories(true)
      setStoriesError('')
      try {
        const data = await apiRequest('/stories')
        if (!cancelled && version === revision.current) {
          data.forEach(story => seen.current.add(story.id))
          setStories(data)
        } else if (!cancelled) await loadStories()
      } catch (error) {
        if (!cancelled) setStoriesError(error.message)
      } finally {
        if (!cancelled) setIsLoadingStories(false)
      }
    }
    socket.on('connect', () => { setLive(true); replyCache.current.clear(); loadStories() })
    function receiveReply(reply, created = false) {
      updateReplies(reply.story_id, previous => {
        const existing = previous.find(item => item.id === reply.id)
        if (existing?.deleted_at && !reply.deleted_at) return previous
        return [...previous.filter(item => item.id !== reply.id), reply]
          .sort((a, b) => a.created_at.localeCompare(b.created_at) || a.id - b.id)
      })
      refreshReplies(reply.story_id).catch(() => replyCache.current.delete(reply.story_id))
      if (created) {
        setReplyPulses(previous => ({ ...previous, [reply.story_id]: reply }))
        clearTimeout(pulseTimers.current.get(reply.story_id))
        pulseTimers.current.set(reply.story_id, setTimeout(() => {
          setReplyPulses(previous => { const next = { ...previous }; delete next[reply.story_id]; return next })
          pulseTimers.current.delete(reply.story_id)
        }, 1600))
      }
    }
    socket.on('reply_created', reply => receiveReply(reply, true))
    socket.on('reply_updated', reply => receiveReply(reply))
    socket.on('reply_deleted', reply => receiveReply(reply))
    socket.on('disconnect', () => setLive(false))
    socket.on('connect_error', () => setLive(false))
    socket.on('story_created', receiveStory)
    socket.on('story_updated', story => {
      revision.current++
      setStories(previous => previous.map(item => item.id === story.id ? { ...item, ...story } : item))
    })
    socket.on('story_deleted', ({ id }) => {
      revision.current++
      setStories(previous => previous.filter(item => item.id !== id))
    })
    loadStories()
    socket.connect()
    const pending = timers.current
    return () => { cancelled = true; socket.disconnect(); pending.forEach(clearTimeout); pending.clear(); pulseTimers.current.forEach(clearTimeout); pulseTimers.current.clear() }
  }, [user])

  async function handlePost(event) {
    event.preventDefault()
    if (!user || isSaving || isLoadingStories) return
    const text = storyText.trim()
    if (!text || text.length > 500) {
      setActionError('Story must be between 1 and 500 characters.')
      return
    }

    setIsSaving(true)
    setActionError('')
    try {
      const newStory = await apiRequest('/stories', {
        method: 'POST',
        body: JSON.stringify({ story: text }),
      })
      receiveStory(newStory)
      setStoryText('')
      setIsFormOpen(false)
    } catch (error) {
      setActionError(error.message)
    } finally {
      setIsSaving(false)
    }
  }

  async function handleEdit(event, storyId) {
    event.preventDefault()
    if (!user || isSaving) return
    const text = editText.trim()
    if (!text || text.length > 500) {
      setActionError('Story must be between 1 and 500 characters.')
      return
    }

    setIsSaving(true)
    setActionError('')
    try {
      const updatedStory = await apiRequest(`/stories/${storyId}`, {
        method: 'PATCH',
        body: JSON.stringify({ story: text }),
      })
      revision.current++
      setStories((previous) => previous.map((story) =>
        story.id === storyId ? { ...story, ...updatedStory } : story
      ))
      setEditingId(null)
      setEditText('')
    } catch (error) {
      setActionError(error.message)
    } finally {
      setIsSaving(false)
    }
  }

  async function handleDelete(storyId) {
    if (!user || isSaving || !window.confirm('Delete this story?')) return

    setIsSaving(true)
    setActionError('')
    try {
      await apiRequest(`/stories/${storyId}`, { method: 'DELETE' })
      revision.current++
      setStories((previous) => previous.filter((story) => story.id !== storyId))
      if (editingId === storyId) {
        setEditingId(null)
        setEditText('')
      }
    } catch (error) {
      setActionError(error.message)
    } finally {
      setIsSaving(false)
    }
  }

  const selectedStories = selection ? stories.filter(story => selection.type === 'person' ? story.user_id === selection.id : story.id === selection.id) : []
  return (
    <section className="community-page">
      <h2>Community</h2>
      <p>Share your stories, experiences, and recommendations.</p>

          {user ? (
        <p>Welcome, {user.name}!</p>
       ) : (
        <Login onLogin={setUser} />
      )}

       {user && (
  <div>
    {isLoadingStories ? (
      <p role="status">Loading stories…</p>
    ) : storiesError ? (
      <p role="alert">{storiesError}</p>
    ) : (
      <>
        <p role="status">{live ? '● Live community' : 'Live updates disconnected'}</p>
        <CommunityNetwork user={user} stories={stories} animated={animated} repliesByStory={repliesByStory} replyPulses={replyPulses} onSelect={setSelection} />
        {selection && <div className="community-reader" role="region" aria-label="Story reader">
          <button type="button" onClick={() => { setSelection(null); setEditingId(null) }}>Close</button>
          <h3>{selection.type === 'person' ? selection.name + ' — stories' : 'Story'}</h3>
          {selectedStories.length === 0 && <p>No stories to display.</p>}
          {selectedStories.map((story) => (
        <article key={story.id}>
          <h3>{story.name}</h3>
          {editingId === story.id ? (
            <form onSubmit={(event) => handleEdit(event, story.id)}>
              <label htmlFor={`edit-story-${story.id}`}>Edit your story</label>
              <textarea
                id={`edit-story-${story.id}`}
                value={editText}
                onChange={(event) => setEditText(event.target.value)}
                maxLength={500}
                required
                disabled={isSaving}
              />
              <button type="submit" disabled={isSaving}>Save</button>
              <button type="button" disabled={isSaving} onClick={() => {
                setEditingId(null)
                setEditText('')
                setActionError('')
              }}>Cancel</button>
            </form>
          ) : (
            <p>{story.story}</p>
          )}
          <small>
            {new Date(story.created_at).toLocaleString()}
          </small>
          {user.id === story.user_id && editingId !== story.id && (
            <div>
              <button type="button" disabled={isSaving} onClick={() => {
                setEditingId(story.id)
                setEditText(story.story)
                setActionError('')
              }}>Edit</button>
              <button type="button" disabled={isSaving} onClick={() => handleDelete(story.id)}>
                Delete
              </button>
            </div>
          )}
          <StoryReplies storyId={story.id} user={user} replies={repliesByStory[story.id] || []} onChange={updateReplies} refreshReplies={refreshReplies} />
        </article>
      ))}
        </div>}
      </>
    )}
  </div>
)}
      {actionError && <p role="alert">{actionError}</p>}
      {user && (
      <button
  type="button"
  disabled={isSaving || isLoadingStories || Boolean(storiesError)}
  className="primary-button share-story-button"
  aria-expanded={isFormOpen}
  aria-controls="story-form"
  onClick={() => setIsFormOpen(!isFormOpen)}
>
  {isFormOpen ? 'Close form' : 'Share a story'}
</button>
      )}

{user && isFormOpen && (
  <form id="story-form" onSubmit={handlePost}>
    <label htmlFor="story-text">Your story</label>

    <textarea
      className="form-input"
      id="story-text"
      name="story"
      value={storyText}
      onChange={(event) => setStoryText(event.target.value)}
      required
      disabled={isSaving}
      rows={5}
      maxLength={500}
      placeholder="Share an experience with your community…"
    />
    <button type="submit" disabled={isSaving || isLoadingStories || Boolean(storiesError)}>
      Post
    </button>
  </form>
)}
    </section>
  )
}

export default Community