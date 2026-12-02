import { useEffect, useMemo, useRef, useState } from 'react'
import { forceSimulation, forceLink, forceManyBody, forceCenter, forceCollide } from 'd3-force'

export default function CommunityNetwork({ user, stories, animated, onSelect }) {
  const container = useRef(null)
  const [width, setWidth] = useState(760)
  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => setWidth(Math.max(280, Math.floor(entry.contentRect.width))))
    observer.observe(container.current)
    return () => observer.disconnect()
  }, [])
  const people = useMemo(() => {
    const authors = new Map([[user.id, { id: user.id, name: user.name }]])
    for (const story of stories) if (!authors.has(story.user_id) && authors.size < 10) authors.set(story.user_id, { id: story.user_id, name: story.name })
    return [...authors.values()]
  }, [user, stories])
  const height = width < 520 ? Math.max(400, people.length * 90) : 480
  const layout = useMemo(() => {
    const nodes = people.map(person => ({ ...person }))
    const links = []
    for (let i = 0; i < nodes.length; i++) for (const j of [i + 1, i + 3]) if (j < nodes.length) links.push({ source: nodes[i].id, target: nodes[j].id })
    const simulation = forceSimulation(nodes).force('link', forceLink(links).id(node => node.id).distance(width < 520 ? 120 : 170)).force('charge', forceManyBody().strength(-420)).force('center', forceCenter(width / 2, height / 2)).force('collision', forceCollide(65)).stop()
    simulation.tick(220)
    nodes.forEach(node => { node.x = Math.max(42, Math.min(width - 42, node.x)); node.y = Math.max(42, Math.min(height - 55, node.y)) })
    return { nodes, links }
  }, [people, width, height])
  const activate = (event, selection) => { if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); onSelect(selection) } }
  return <div ref={container} className="community-network">
    <svg viewBox={`0 0 ${width} ${height}`} aria-label="Community story network">
      {layout.links.map((link, i) => <line key={i} x1={link.source.x} y1={link.source.y} x2={link.target.x} y2={link.target.y} className="network-link" />)}
      {layout.nodes.map((node, i) => {
        const latest = stories.find(story => story.user_id === node.id)
        const edge = layout.links.find(link => link.source.id === node.id) || layout.links.find(link => link.target.id === node.id)
        const other = edge ? (edge.source.id === node.id ? edge.target : edge.source) : { x: node.x, y: node.y + 120 }
        const x = node.x + (other.x - node.x) * .42
        const y = node.y + (other.y - node.y) * .42
        const person = { type: 'person', id: node.id, name: node.name }
        return <g key={node.id}>
          {latest && animated[latest.id] && <line key={latest.id} x1={node.x} y1={node.y} x2={x} y2={y} className="network-pulse" pathLength="1" />}
          {latest && <g key={latest.id} transform={`translate(${x},${y})`} className="network-click" role="button" tabIndex="0" aria-label={`Read story by ${node.name}`} onClick={() => onSelect({ type: 'story', id: latest.id })} onKeyDown={event => activate(event, { type: 'story', id: latest.id })}>
            <g className={animated[latest.id] ? 'network-emerge' : ''}><rect x="-54" y="-13" width="108" height="26" rx="13" className="network-bubble" /><text textAnchor="middle" y="4" className="network-preview">{latest.story.slice(0, 13)}{latest.story.length > 13 ? '…' : ''}</text></g>
          </g>}
          <g transform={`translate(${node.x},${node.y})`} className="network-click" role="button" tabIndex="0" aria-label={`Read all stories by ${node.name}`} onClick={() => onSelect(person)} onKeyDown={event => activate(event, person)}>
            <circle r="25" fill={['#747B56','#96764B','#C47746','#CF9693','#323B2A'][i % 5]} /><circle cy="-6" r="7" fill="#F7F3E9" /><path d="M-13 13 Q-13 3 0 3 Q13 3 13 13Z" fill="#F7F3E9" /><text y="40" textAnchor="middle" className="network-name">{node.name.slice(0, 14)}</text>
          </g>
        </g>
      })}
    </svg>
    <p className="network-hint">Select a person to read all their stories, or a bubble to read one.</p>
    <div className="network-story-index" aria-label="All community stories">{stories.map(story => <button key={story.id} type="button" onClick={() => onSelect({ type: 'story', id: story.id })}>{story.name}: {story.story.slice(0, 45)}</button>)}</div>
  </div>
}
