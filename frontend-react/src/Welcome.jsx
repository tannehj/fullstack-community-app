import './Welcome.css'

const discoveryCards = [
  { title: 'New beginnings', style: 'hub-beginnings' },
  { title: 'Everyday living', style: 'hub-everyday' },
  { title: 'Closer to home', style: 'hub-home' },
]

function Welcome({ onGetStarted }) {
  return (
    <div className="hub-welcome">
      <section className="hub-hero" aria-labelledby="welcome-heading">
        <div className="hub-placeholder hub-hero-image" aria-hidden="true">
          Future hero image
        </div>
        <div className="hub-hero-copy">
          <div>
            <p className="hub-eyebrow">A NEW CHAPTER</p>
            <h2 id="welcome-heading">
              <span>Finding</span>
              <span>your place</span>
              <em>in the world.</em>
            </h2>
          </div>
          <div>
            <p>A space to discover, understand, and make everyday life in America a little more familiar.</p>
            <button className="hub-button hub-primary" type="button" onClick={onGetStarted}>
              BEGIN YOUR JOURNEY →
            </button>
          </div>
        </div>
      </section>

      <section className="hub-discovery" aria-labelledby="discovery-heading">
        <p className="hub-eyebrow">LIFE, ONE STEP AT A TIME</p>
        <h2 id="discovery-heading">Make yourself at home.</h2>
        <div className="hub-cards">
          {discoveryCards.map((card) => (
            <figure className="hub-card" key={card.title}>
              <div className={`hub-placeholder ${card.style}`} aria-hidden="true">
                Future image
              </div>
              <figcaption>{card.title}</figcaption>
            </figure>
          ))}
        </div>
      </section>

      <section className="hub-journey" aria-labelledby="journey-heading">
        <div className="hub-journey-copy">
          <h2 id="journey-heading">Every journey has a story.</h2>
          <div>
            <p>Let's get to know yours.</p>
            <button className="hub-button hub-secondary" type="button" onClick={onGetStarted}>
              GET STARTED →
            </button>
          </div>
        </div>
        <div className="hub-placeholder hub-journey-image" aria-hidden="true">
          Future journey image
        </div>
      </section>
    </div>
  )
}

export default Welcome
