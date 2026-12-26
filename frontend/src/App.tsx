import { lazy, Suspense } from 'react'
import { BrowserRouter, Routes, Route } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { AuthProvider } from './components/AuthContext'
import { Layout } from './components/Layout'
import { LoginGate } from './components/LoginGate'

const LandingPage = lazy(() => import('./pages/LandingPage').then((m) => ({ default: m.LandingPage })))
const AdminLoginPage = lazy(() => import('./pages/LoginPage').then((m) => ({ default: m.AdminLoginPage })))
const CustomerLoginPage = lazy(() => import('./pages/LoginPage').then((m) => ({ default: m.CustomerLoginPage })))
const CustomerDashboardPage = lazy(() => import('./pages/CustomerDashboardPage').then((m) => ({ default: m.CustomerDashboardPage })))
const CustomerChatPage = lazy(() => import('./pages/CustomerDashboardPage').then((m) => ({ default: m.CustomerChatPage })))
const OverviewPage = lazy(() => import('./pages/OverviewPage').then((m) => ({ default: m.OverviewPage })))
const ShipmentsPage = lazy(() => import('./pages/ShipmentsPage').then((m) => ({ default: m.ShipmentsPage })))
const ChatPage = lazy(() => import('./pages/ChatPage').then((m) => ({ default: m.ChatPage })))
const ConversationsPage = lazy(() => import('./pages/ConversationsPage').then((m) => ({ default: m.ConversationsPage })))
const TimelinePage = lazy(() => import('./pages/TimelinePage').then((m) => ({ default: m.TimelinePage })))
const EvaluationsPage = lazy(() => import('./pages/EvaluationsPage').then((m) => ({ default: m.EvaluationsPage })))
const BrandsPage = lazy(() => import('./pages/BrandsPage').then((m) => ({ default: m.BrandsPage })))
const HealthPage = lazy(() => import('./pages/HealthPage').then((m) => ({ default: m.HealthPage })))
const CustomersPage = lazy(() => import('./pages/CustomersPage').then((m) => ({ default: m.CustomersPage })))

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      staleTime: 10000,
      refetchOnWindowFocus: false,
    },
  },
})

export function App() {
  const competitionDemoMode =
    import.meta.env.VITE_COMPETITION_DEMO_MODE === 'true'

  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <BrowserRouter>
          {competitionDemoMode && (
            <div
              role="status"
              aria-live="polite"
              className="sticky top-0 z-[60] border-b border-amber-400 bg-amber-300 px-3 py-2 text-center text-xs font-bold tracking-wide text-amber-950 sm:text-sm"
            >
              DEMO MODE — SIMULATED TMS DATA
              <span className="ml-1 font-medium tracking-normal">
                Shipment records and TMS actions are simulated; no carrier is updated.
              </span>
            </div>
          )}
          <Suspense fallback={<div role="status" className="p-6 text-sm text-gray-500">Loading page…</div>}>
          <Routes>
            <Route path="/" element={<LandingPage />} />
            <Route path="/admin/login" element={<AdminLoginPage />} />
            <Route path="/customer/login" element={<CustomerLoginPage />} />
            <Route path="/customer/dashboard" element={<CustomerDashboardPage />} />
            <Route path="/customer/chat/:conversationId" element={<CustomerChatPage />} />
            <Route element={<Layout />}>
              <Route path="/chat" element={<ChatPage />} />
              <Route path="/admin/dashboard" element={<LoginGate><OverviewPage /></LoginGate>} />
              <Route
                path="/shipments"
                element={
                  <LoginGate>
                    <ShipmentsPage />
                  </LoginGate>
                }
              />
              <Route
                path="/customers"
                element={
                  <LoginGate>
                    <CustomersPage />
                  </LoginGate>
                }
              />
              <Route
                path="/conversations"
                element={
                  <LoginGate>
                    <ConversationsPage />
                  </LoginGate>
                }
              />
              <Route
                path="/timeline"
                element={
                  <LoginGate>
                    <TimelinePage />
                  </LoginGate>
                }
              />
              <Route
                path="/evaluations"
                element={
                  <LoginGate>
                    <EvaluationsPage />
                  </LoginGate>
                }
              />
              <Route
                path="/brands"
                element={
                  <LoginGate>
                    <BrandsPage />
                  </LoginGate>
                }
              />
              <Route
                path="/health"
                element={
                  <LoginGate>
                    <HealthPage />
                  </LoginGate>
                }
              />
            </Route>
          </Routes>
          </Suspense>
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  )
}

export default App
