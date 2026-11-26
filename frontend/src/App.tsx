import { HealthStatus } from './components/HealthStatus'
import './App.css'

export function App() {
  return (
    <main className="app">
      <header className="app__header">
        <h1 className="app__title">agent-demo</h1>
        <p className="app__subtitle">FastAPI + Vite + React + TypeScript 前后端联调骨架</p>
      </header>
      <HealthStatus />
    </main>
  )
}
