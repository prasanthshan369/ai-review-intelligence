import { Link } from 'react-router'
import { Card } from '@/shared/ui/Card'

export function NotFoundPage() {
  return (
    <Card>
      <h1 className="text-xl font-semibold tracking-tight text-text">Page not found</h1>
      <p className="mt-2 text-sm text-muted">The requested route does not exist.</p>
      <Link
        to="/"
        className="mt-4 inline-block rounded text-sm font-medium text-brand underline underline-offset-4 hover:text-brand-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring"
      >
        Back to Upload
      </Link>
    </Card>
  )
}
