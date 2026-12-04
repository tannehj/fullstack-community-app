import { useEffect, useMemo, useRef, useState } from 'react'
import { forceSimulation, forceLink, forceManyBody, forceCenter, forceCollide } from 'd3-force'

export default function CommunityNetwork({ user, stories, animated, repliesByStory, replyPulses, onSelect }) {
  const container = useRef(null)
  const [width, setWidth] = useState(760)
  const [viewportHeight, setViewportHeight] = useState(window.innerHeight)
  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => setWidth(Math.max(1, Math.floor(entry.contentRect.width))))
    observer.observe(container.current)
    const resize = () => setViewportHeight(window.innerHeight)
    window.addEventListener('resize', resize)
    return () => { observer.disconnect(); window.removeEventListener('resize', resize) }
  }, [])
  const people = useMemo(() => {
    const authors = new Map([[user.id, { id: user.id, name: user.name }]])
    for (const story of stories) if (!authors.has(story.user_id) && authors.size < 10) authors.set(story.user_id, { id: story.user_id, name: story.name })
    return [...authors.values()]
  }, [user, stories])
  const height = width < 520 ? Math.max(400, viewportHeight * .65, people.length * 100) : Math.max(480, viewportHeight - 230)
  const layout = useMemo(() => {
    const nodes = people.map(person => ({ ...person }))
    const links = []
    for (let i = 0; i < nodes.length; i++) for (const j of [i + 1, i + 3]) if (j < nodes.length) links.push({ source: nodes[i].id, target: nodes[j].id })
    const distance = Math.max(110, Math.min(width * .55, Math.sqrt(width * height / Math.max(nodes.length, 2)) * .85))
    const simulation = forceSimulation(nodes).force('link', forceLink(links).id(node => node.id).distance(distance)).force('charge', forceManyBody().strength(-Math.max(420, distance * 5))).force('center', forceCenter(width / 2, height / 2)).force('collision', forceCollide(65)).stop()
    simulation.tick(220)
    // Fit the entire graph into the available canvas, preserving node sizes.
    const minX = Math.min(...nodes.map(node => node.x))
    const maxX = Math.max(...nodes.map(node => node.x))
    const minY = Math.min(...nodes.map(node => node.y))
    const maxY = Math.max(...nodes.map(node => node.y))
    const padX = Math.min(76, width * .23)
    const padY = 76
    const scaleX = maxX > minX ? (width - 2 * padX) / (maxX - minX) : 1
    const scaleY = maxY > minY ? (height - 2 * padY) / (maxY - minY) : 1
    nodes.forEach(node => {
      node.x = maxX > minX ? padX + (node.x - minX) * scaleX : width / 2
      node.y = maxY > minY ? padY + (node.y - minY) * scaleY : height / 2
    })
    return { nodes, links }
  }, [people, width, height])
  const count = id => repliesByStory[id]?.filter(reply => !reply.deleted_at).length
  const activate = (event, selection) => { if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); onSelect(selection) } }
  return <div ref={container} className="community-network">
    <svg viewBox={`0 0 ${width} ${height}`} aria-label="Community story network">
      {layout.links.map((link, i) => <line key={i} x1={link.source.x} y1={link.source.y} x2={link.target.x} y2={link.target.y} className="network-link" />)}
      {layout.nodes.map((node, i) => {
        const latest = stories.find(story => story.user_id === node.id)
        const edge = layout.links.find(link => link.source.id === node.id) || layout.links.find(link => link.target.id === node.id)
        const other = edge ? (edge.source.id === node.id ? edge.target : edge.source) : { x: node.x, y: node.y + 120 }
        const x = node.x + (other.x - node.x) * .38
        const y = node.y + (other.y - node.y) * .38
        const pulse = latest && replyPulses[latest.id]
        const sender = pulse && layout.nodes.find(item => item.id === pulse.user_id)
        const origin = sender && sender.id !== node.id ? sender : node
        const person = { type: 'person', id: node.id, name: node.name }
        return <g key={node.id}>
          {latest && animated[latest.id] && <line key={latest.id} x1={node.x} y1={node.y} x2={x} y2={y} className="network-pulse" pathLength="1" />}
          {pulse && <line key={`reply-${pulse.id}`} x1={origin.x} y1={origin.y} x2={x} y2={y} className="network-pulse" pathLength="1" />}
          {latest && <g key={latest.id} transform={`translate(${x},${y})`} className="network-click" role="button" tabIndex="0" aria-label={`Read story by ${node.name}, ${count(latest.id) ?? "unknown number of"} replies`} onClick={() => onSelect({ type: 'story', id: latest.id })} onKeyDown={event => activate(event, { type: 'story', id: latest.id })}>
            <g className={animated[latest.id] ? 'network-emerge' : ''}><rect x="-54" y="-13" width="108" height="40" rx="13" className="network-bubble" /><text textAnchor="middle" y="4" className="network-preview">{latest.story.slice(0, 13)}{latest.story.length > 13 ? '…' : ''}</text><text textAnchor="middle" y="19" className="network-reply-count">{count(latest.id) ?? '…'} replies</text></g>
          </g>}
          <g transform={`translate(${node.x},${node.y})`} className="network-click" role="button" tabIndex="0" aria-label={`Read all stories by ${node.name}`} onClick={() => onSelect(person)} onKeyDown={event => activate(event, person)}>
            <circle r="25" fill={['#747B56','#96764B','#C47746','#CF9693','#323B2A'][i % 5]} /><circle cy="-6" r="7" fill="#F7F3E9" /><path d="M-13 13 Q-13 3 0 3 Q13 3 13 13Z" fill="#F7F3E9" /><text y="40" textAnchor="middle" className="network-name">{node.name.slice(0, 14)}</text>
          </g>
        </g>
      })}
    </svg>
    <p className="network-hint">Select a person to read all their stories, or a bubble to read one.</p>
    <div className="network-story-index" aria-label="All community stories">{stories.map(story => <button key={story.id} type="button" onClick={() => onSelect({ type: 'story', id: story.id })}>{story.name}: {story.story.slice(0, 45)} · {count(story.id) ?? '…'} replies</button>)}</div>
  </div>
}
