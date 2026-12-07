import { SlidersHorizontal, Upload } from 'lucide-react'
import { NavLink, Outlet } from 'react-router'
import { HealthBadge } from '@/app/layout/HealthBadge'
import { ThemeToggle } from '@/app/layout/ThemeToggle'

const navLinkClass = ({ isActive }: { isActive: boolean }) =>
  [
    'inline-flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-medium transition-colors',
    'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring',
    isActive
      ? 'bg-brand text-brand-foreground'
      : 'text-muted hover:bg-surface-muted hover:text-text',
  ].join(' ')

export function AppLayout() {
  return (
    <div className="min-h-screen bg-bg text-text">
      <header className="border-b border-border bg-surface">
        <div className="flex w-full flex-wrap items-center justify-between gap-4 px-4 py-3 sm:px-6 lg:px-8">
          <div className="flex flex-wrap items-center gap-6">
            <span className="text-base font-semibold tracking-tight text-text">
              AI Review Intelligence
            </span>
            <nav aria-label="Main navigation" className="flex items-center gap-2">
              <NavLink to="/" end className={navLinkClass}>
                <Upload className="h-4 w-4" aria-hidden="true" />
                Upload
              </NavLink>
              <NavLink to="/brands" className={navLinkClass}>
                <SlidersHorizontal className="h-4 w-4" aria-hidden="true" />
                Brand Settings
              </NavLink>
            </nav>
          </div>
          <div className="flex items-center gap-3">
            <HealthBadge />
            <ThemeToggle />
          </div>
        </div>
      </header>
      <main className="w-full px-4 py-6 sm:px-6 lg:px-8">
        <Outlet />
      </main>
    </div>
  )
}
