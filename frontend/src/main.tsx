import { createRoot } from 'react-dom/client'
import '@fontsource-variable/inter'
import './style.css'
import './ui.css'
import { Component, type ReactNode } from 'react'
class Boundary extends Component<{ children: ReactNode }> {
  state = { failed: false }
  static getDerivedStateFromError() {
    return { failed: true }
  }
  render() {
    return this.state.failed ? (
      <main className="phone">
        <h1>Unable to display this page</h1>
        <button onClick={() => location.reload()}>Reload</button>
      </main>
    ) : (
      this.props.children
    )
  }
}
import { AccessPage } from './pages/AccessPage'

const path = location.pathname
if (path === '/join') {
  window.addEventListener('hashchange', () => {
    if (location.hash) location.reload()
  })
}
const code = path === '/join' ? location.hash.slice(1) : ''
if (code) history.replaceState(null, '', '/join')
createRoot(document.getElementById('root')!).render(
  <Boundary>
    <AccessPage path={path === '/' ? '/operator' : path} code={code} />
  </Boundary>,
)
