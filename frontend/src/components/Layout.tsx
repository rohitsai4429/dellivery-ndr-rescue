import { useEffect, useState } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import {
  LayoutDashboard,
  Package,
  Users,
  MessageCircle,
  MessageSquare,
  Clock3,
  BarChart3,
  Store,
  Activity,
  Menu,
  X,
  LogOut,
  Box,
  Moon,
  Sun,
  PanelLeftClose,
  PanelLeftOpen,
} from 'lucide-react'
import { cn } from '../lib/utils'
import { useAuth } from './AuthContext'

const NAV_ITEMS = [
  { to: '/admin/dashboard', label: 'Overview', icon: LayoutDashboard, public: false },
  { to: '/shipments', label: 'Shipments', icon: Package, public: false },
  { to: '/customers', label: 'Customers', icon: Users, public: false },
  { to: '/conversations', label: 'Conversations', icon: MessageSquare, public: false },
  { to: '/chat', label: 'Customer Chat', icon: MessageCircle, public: true },
  { to: '/timeline', label: 'Timeline', icon: Clock3, public: false },
  { to: '/evaluations', label: 'Evaluations', icon: BarChart3, public: false },
  { to: '/brands', label: 'Brand Settings', icon: Store, public: false },
  { to: '/health', label: 'System Health', icon: Activity, public: false },
]

export function Layout() {
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [sidebarCollapsed, setSidebarCollapsed] = useState(
    () => localStorage.getItem('dellivery-sidebar-collapsed') === 'true'
  )
  const [darkMode, setDarkMode] = useState(() => localStorage.getItem('dellivery-theme') === 'dark')
  const { authenticated, tenantPrefix, logout } = useAuth()
  const location = useLocation()
  const navigate = useNavigate()

  useEffect(() => {
    document.documentElement.classList.toggle('dark', darkMode)
    localStorage.setItem('dellivery-theme', darkMode ? 'dark' : 'light')
  }, [darkMode])

  useEffect(() => {
    localStorage.setItem('dellivery-sidebar-collapsed', String(sidebarCollapsed))
  }, [sidebarCollapsed])

  const currentLabel =
    location.pathname === '/chat'
      ? 'Customer Chat'
      : NAV_ITEMS.find((i) =>
          i.to === '/admin/dashboard'
            ? location.pathname === '/admin/dashboard'
            : location.pathname.startsWith(i.to)
        )?.label || 'Operations'

  return (
    <div className="min-h-screen flex bg-slate-50 text-slate-900">
      {/* Mobile overlay */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-30 bg-slate-900/60 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Dark Navy Sidebar */}
      <aside
        className={cn(
          'fixed inset-y-0 left-0 z-40 w-[224px] bg-[#0d1834] text-slate-200 flex flex-col transition-all duration-200 lg:static lg:translate-x-0 lg:shrink-0',
          sidebarCollapsed ? 'lg:w-[76px]' : 'lg:w-[224px]',
          sidebarOpen ? 'translate-x-0' : '-translate-x-full'
        )}
      >
        <div className={cn('h-[88px] flex items-center justify-between', sidebarCollapsed ? 'px-5 lg:justify-center lg:px-0' : 'px-5')}>
          <div className={cn('flex items-center gap-3', sidebarCollapsed && 'lg:gap-0')}>
            <div className="w-10 h-10 rounded-lg bg-[#143b5a] flex items-center justify-center text-[#24c8ca]">
              <Box className="w-8 h-8" strokeWidth={1.8} />
            </div>
            <div className={cn('leading-tight', sidebarCollapsed && 'lg:hidden')}>
              <div className="text-[17px] font-bold text-white tracking-tight">Dellivery</div>
              <div className="text-[12px] text-slate-200 font-medium">NDR Rescue AI</div>
            </div>
          </div>
          <button
            className="lg:hidden text-slate-400 hover:text-white"
            onClick={() => setSidebarOpen(false)}
            aria-label="Close menu"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <nav className="flex-1 px-3 py-1 space-y-1 overflow-y-auto">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === '/admin/dashboard'}
              title={sidebarCollapsed ? label : undefined}
              onClick={() => setSidebarOpen(false)}
              className={({ isActive }) =>
                cn(
                  'flex items-center gap-3 px-4 py-2.5 rounded-lg text-[13px] font-semibold transition-colors',
                  sidebarCollapsed && 'lg:justify-center lg:px-0',
                  isActive
                    ? 'bg-[#075d70] text-white shadow-sm'
                    : 'text-slate-200 hover:text-white hover:bg-white/5'
                )
              }
            >
              <Icon className="w-4 h-4 shrink-0" />
              <span className={cn(sidebarCollapsed && 'lg:hidden')}>{label}</span>
            </NavLink>
          ))}

        </nav>

        <div className={cn('p-3', sidebarCollapsed && 'lg:px-2')}>
          <div className={cn('flex items-center gap-3 px-2 py-3', sidebarCollapsed && 'lg:justify-center lg:px-0')}>
            <div className="w-9 h-9 rounded-full bg-slate-500 flex items-center justify-center text-sm font-bold text-white">A</div>
            <div className={cn('min-w-0', sidebarCollapsed && 'lg:hidden')}>
              <div className="text-[13px] font-semibold text-white">Admin</div>
              <div className="text-[11px] text-slate-300 truncate">{authenticated ? `delivery_ops${tenantPrefix ? ` ${tenantPrefix}` : ''}` : 'delivery_ops'}</div>
            </div>
          </div>
          {authenticated && (
            <button
              onClick={async () => {
                await logout()
                navigate('/', { replace: true })
              }}
              title="Sign out"
              aria-label="Sign out"
              className={cn('w-full flex items-center justify-center gap-2 px-3 py-2 rounded-lg text-xs font-medium text-slate-300 hover:text-white hover:bg-slate-800 transition-colors', sidebarCollapsed && 'lg:px-0')}
            >
              <LogOut className="w-3.5 h-3.5" />
              <span className={cn(sidebarCollapsed && 'lg:hidden')}>Sign out</span>
            </button>
          )}
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-16 bg-white border-b border-slate-100 px-4 lg:px-6 flex items-center justify-between sticky top-0 z-20">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setSidebarCollapsed((collapsed) => !collapsed)}
              aria-label={`${sidebarCollapsed ? 'Expand' : 'Collapse'} navigation`}
              title={`${sidebarCollapsed ? 'Expand' : 'Collapse'} navigation`}
              className="hidden lg:inline-flex p-1.5 rounded-lg text-slate-600 hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-500"
            >
              {sidebarCollapsed ? <PanelLeftOpen className="w-5 h-5" /> : <PanelLeftClose className="w-5 h-5" />}
            </button>
            <button
              className="lg:hidden p-1.5 rounded-lg text-slate-600 hover:bg-slate-100"
              onClick={() => setSidebarOpen(true)}
              aria-label="Open menu"
            >
              <Menu className="w-5 h-5" />
            </button>
            <h1 className="text-base font-semibold text-slate-900 lg:hidden">{currentLabel}</h1>
          </div>
          <button
            type="button"
            onClick={() => setDarkMode((enabled) => !enabled)}
            aria-label={`Switch to ${darkMode ? 'light' : 'dark'} mode`}
            aria-pressed={darkMode}
            title={`Switch to ${darkMode ? 'light' : 'dark'} mode`}
            className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm font-medium text-slate-700 shadow-sm hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-500"
          >
            {darkMode ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            <span className="hidden sm:inline">{darkMode ? 'Light mode' : 'Dark mode'}</span>
          </button>
        </header>

        <main className="flex-1 p-4 lg:p-6 max-w-[1600px] w-full mx-auto">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
