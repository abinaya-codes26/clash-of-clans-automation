import { Component, lazy, Suspense, type ErrorInfo, type ReactNode } from 'react'
import { Link, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { SiteLayout } from './components/SiteLayout'
import { FeaturePage } from './pages/FeaturePage'
import { LandingPage } from './pages/LandingPage'

const WorkflowBuilderPage = lazy(() => import('./pages/WorkflowBuilderPage').then((module) => ({ default: module.WorkflowBuilderPage })))
const RecoveryPage = lazy(() => import('./pages/RecoveryPage').then((module) => ({ default: module.RecoveryPage })))
const SafetyPage = lazy(() => import('./pages/SafetyPage').then((module) => ({ default: module.SafetyPage })))
const ExecutionMonitorPage = lazy(() => import('./pages/ExecutionMonitorPage').then((module) => ({ default: module.ExecutionMonitorPage })))

class RouteErrorBoundary extends Component<{ children: ReactNode }, { hasError: boolean }> {
  state = { hasError: false }

  static getDerivedStateFromError() {
    return { hasError: true }
  }

  componentDidCatch(error: Error, errorInfo: ErrorInfo) {
    console.error('Page rendering failed:', error, errorInfo)
  }

  render() {
    if (this.state.hasError) {
      return (
        <section className="page-error-state" role="alert">
          <div className="page-error-panel">
            <span className="section-kicker">PAGE DISPLAY ERROR</span>
            <h1>This page couldn’t be rendered</h1>
            <p>A page failed while loading. Reload it, or return to the landing page; the site navigation remains available.</p>
            <div className="page-error-actions">
              <button className="button button--primary" type="button" onClick={() => window.location.reload()}>Reload page</button>
              <Link className="button button--quiet" to="/#home">Return to Home</Link>
            </div>
          </div>
        </section>
      )
    }

    return this.props.children
  }
}

function RoutedPages() {
  const location = useLocation()

  return (
    <RouteErrorBoundary key={location.pathname}>
      <Routes>
        <Route path="/" element={<LandingPage />} />
        <Route path="/workflow-builder" element={
          <Suspense fallback={<div role="status" style={{ minHeight: 420, display: 'grid', placeItems: 'center', color: '#A7AEC4' }}>Loading Visual Workflow Builder…</div>}>
            <WorkflowBuilderPage />
          </Suspense>
        } />
        <Route path="/recovery" element={
          <Suspense fallback={<div role="status" style={{ minHeight: 420, display: 'grid', placeItems: 'center', color: '#A7AEC4' }}>Loading Recovery Center…</div>}>
            <RecoveryPage />
          </Suspense>
        } />
        <Route path="/safety" element={
          <Suspense fallback={<div role="status" style={{ minHeight: 420, display: 'grid', placeItems: 'center', color: '#A7AEC4' }}>Loading Safety Center…</div>}>
            <SafetyPage />
          </Suspense>
        } />
        <Route path="/execution-monitor" element={
          <Suspense fallback={<div role="status" style={{ minHeight: 420, display: 'grid', placeItems: 'center', color: '#A7AEC4' }}>Loading Execution Monitor…</div>}>
            <ExecutionMonitorPage />
          </Suspense>
        } />
        <Route path="/features/:slug" element={<FeaturePage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </RouteErrorBoundary>
  )
}

function App() {
  return (
    <SiteLayout>
      <RoutedPages />
    </SiteLayout>
  )
}

export default App
