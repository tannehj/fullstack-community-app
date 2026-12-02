function Welcome({ onGetStarted }) {
  return (
    <section aria-labelledby="welcome-heading">
      <h2 id="welcome-heading">Welcome to The Hub</h2>
      <p>Discover, understand, and navigate everyday life in America.</p>
      <button type="button" onClick={onGetStarted}>
        Get Started
      </button>
    </section>
  )
}

export default Welcome
