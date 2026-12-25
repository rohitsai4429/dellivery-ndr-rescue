import { BrowserRouter, Routes, Route } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { AuthProvider } from './components/AuthContext'
import { Layout } from './components/Layout'
import { LoginGate } from './components/LoginGate'
import { OverviewPage } from './pages/OverviewPage'
import { ShipmentsPage } from './pages/ShipmentsPage'
import { ChatPage } from './pages/ChatPage'
import { ConversationsPage } from './pages/ConversationsPage'
import { TimelinePage } from './pages/TimelinePage'
import { EvaluationsPage } from './pages/EvaluationsPage'
import { BrandsPage } from './pages/BrandsPage'
import { HealthPage } from './pages/HealthPage'
import { CustomersPage } from './pages/CustomersPage'
import { LandingPage } from './pages/LandingPage'
import { AdminLoginPage, CustomerLoginPage } from './pages/LoginPage'
import { CustomerDashboardPage, CustomerChatPage } from './pages/CustomerDashboardPage'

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
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <BrowserRouter>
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
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  )
}

export default App
