import { Suspense } from 'react'
import { LogOut, MessageSquareReply, SlidersHorizontal, Upload } from 'lucide-react'
import { Link, NavLink, Outlet } from 'react-router'
import { HealthBadge } from '@/app/layout/HealthBadge'
import { ThemeToggle } from '@/app/layout/ThemeToggle'
import { useAuth } from '@/features/auth/AuthContext'
import { Button } from '@/shared/ui/Button'
import { CenteredLoader } from '@/shared/ui/CenteredLoader'

const navLinkClass = ({ isActive }: { isActive: boolean }) =>
  [
    'inline-flex shrink-0 items-center gap-2 whitespace-nowrap rounded-lg px-3 py-2 text-sm font-medium transition-colors',
    'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring',
    isActive
      ? 'bg-brand text-brand-foreground'
      : 'text-muted hover:bg-surface-muted hover:text-text',
  ].join(' ')

// Short labels keep the header to one row on desktop (two on phones); full agent names are
// the page titles.
const NAV_ITEMS = [
  // Review analysis results open from an upload (/results/:jobId), so there is no list page.
  { to: '/', label: 'Upload & Analyse', icon: Upload, end: true },
  { to: '/responses', label: 'Replies & Approvals', icon: MessageSquareReply, end: false },
  { to: '/brands', label: 'Brand Settings', icon: SlidersHorizontal, end: false },
] as const

export function AppLayout() {
  const { isAuthenticated, logout } = useAuth()

  return (
    <div className="flex min-h-screen flex-col bg-bg text-text">
      <header className="border-b border-border bg-surface">
        <div className="flex w-full flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3 sm:flex-nowrap sm:px-6 lg:px-8">
          <Link
            to="/"
            className="hidden shrink-0 cursor-pointer rounded-md text-base font-semibold tracking-tight text-text transition-opacity hover:opacity-80 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring lg:inline"
          >
            AI Review Intelligence
          </Link>
          <nav
            aria-label="Main navigation"
            className="order-last flex w-full min-w-0 items-center gap-1 overflow-x-auto sm:order-none sm:w-auto sm:flex-1"
          >
            {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
              <NavLink key={to} to={to} end={end} className={navLinkClass}>
                <Icon className="h-4 w-4" aria-hidden="true" />
                {label}
              </NavLink>
            ))}
          </nav>
          <div className="ml-auto flex shrink-0 items-center gap-2 sm:ml-0 sm:gap-3">
            <HealthBadge />
            <ThemeToggle />
            {isAuthenticated ? (
              <>
                <span className="hidden h-5 w-px bg-border sm:inline-block" aria-hidden="true" />
                <Button
                  variant="danger"
                  size="sm"
                  onClick={logout}
                  aria-label="Log out"
                  className="h-9"
                >
                  <LogOut className="h-4 w-4" aria-hidden="true" />
                  <span className="hidden sm:inline">Log out</span>
                </Button>
              </>
            ) : null}
          </div>
        </div>
      </header>
      <main className="flex w-full flex-1 flex-col px-4 pt-6 pb-6 sm:px-6 sm:pb-6 lg:px-8 lg:pb-8">
        <Suspense fallback={<CenteredLoader label="Loading page…" />}>
          <Outlet />
        </Suspense>
      </main>
    </div>
  )
}
