import Community from './Community.jsx'
import Resources from './Resources.jsx'

import { useState } from 'react'

const sections = {
  community: {
    title: 'Community',
    description: 'Share your stories, experiences, and recommendations.',
  },
  resources: {
    title: 'Discover',
    description: 'Find documents and articles explained in simple language.',
  },
  directory: {
    title: 'Directory',
    description: 'Discover African restaurants and stores by city.',
  },
}

function App() {
  const [activeSection, setActiveSection] = useState('resources')
  const currentSection = sections[activeSection]

  return (
    <>
      <header className="hub-header">
        <h1>THE HUB</h1>

        <nav aria-label="Main navigation">
          {['resources', 'community', 'directory'].map((key) => (
            <button
              key={key}
              type="button"
              aria-pressed={activeSection === key}
              onClick={() => setActiveSection(key)}
            >
              {sections[key].title}
            </button>
          ))}
        </nav>
      </header>

      <main>
        {activeSection === 'community' ? (
          <Community />
        ) : activeSection === 'resources' ? (
          <Resources />
        ) : (
          <section>
            <h2>{currentSection.title}</h2>
            <p>{currentSection.description}</p>
          </section>
        )}
      </main>
    </>
  )
}

export default App