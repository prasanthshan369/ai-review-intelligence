import { useState, type FormEvent, type ReactNode } from 'react'
import { useMutation } from '@tanstack/react-query'
import { Loader2, Lock } from 'lucide-react'
import { HealthBadge } from '@/app/layout/HealthBadge'
import { ThemeToggle } from '@/app/layout/ThemeToggle'
import { useAuth } from '@/features/auth/AuthContext'
import { verifyPasscode } from '@/shared/api/auth'
import { Button } from '@/shared/ui/Button'
import { Card } from '@/shared/ui/Card'
import { ErrorMessage } from '@/shared/ui/ErrorMessage'

export function PasscodeGate({ children }: { children: ReactNode }) {
  const { isAuthenticated, sessionMessage, login } = useAuth()
  const [passcode, setPasscode] = useState('')
  const mutation = useMutation({
    mutationFn: (code: string) => verifyPasscode(code),
    onSuccess: (data) => {
      setPasscode('')
      login(data.access_token, data.expires_at)
    },
  })

  if (isAuthenticated) {
    return <>{children}</>
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const trimmed = passcode.trim()
    if (!trimmed || mutation.isPending) {
      return
    }
    mutation.mutate(trimmed)
  }

  return (
    <div className="flex min-h-screen flex-col bg-bg text-text">
      <header className="border-b border-border bg-surface">
        <div className="flex items-center justify-between px-4 py-3 sm:px-6 lg:px-8">
          <span className="text-base font-semibold tracking-tight text-text">
            AI Review Intelligence
          </span>
          <div className="flex items-center gap-2 sm:gap-3">
            <HealthBadge />
            <ThemeToggle />
          </div>
        </div>
      </header>

      <main className="flex flex-1 items-center justify-center px-4 py-12">
        <Card className="w-full max-w-md space-y-5">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-brand/10 text-brand">
              <Lock className="h-5 w-5" aria-hidden="true" />
            </div>
            <div>
              <h1 className="text-lg font-semibold tracking-tight text-text">Demo Access</h1>
              <p className="text-xs text-muted">
                Enter the shared ProManage demo passcode (valid for 7 days).
              </p>
            </div>
          </div>

          {sessionMessage ? (
            <ErrorMessage title="Session required" error={{ message: sessionMessage }} />
          ) : null}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label htmlFor="demo-passcode-input" className="block text-xs font-medium text-text">
                Demo passcode
              </label>
              <input
                id="demo-passcode-input"
                type="password"
                autoComplete="current-password"
                placeholder="Enter demo passcode"
                value={passcode}
                onChange={(event) => {
                  setPasscode(event.target.value)
                  if (mutation.isError) {
                    mutation.reset()
                  }
                }}
                disabled={mutation.isPending}
                className="mt-1 w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-text placeholder:text-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring disabled:opacity-50"
              />
            </div>

            {mutation.isError ? (
              <ErrorMessage title="Access denied" error={mutation.error} />
            ) : null}

            <Button
              type="submit"
              variant="primary"
              disabled={!passcode.trim() || mutation.isPending}
              className="w-full"
            >
              {mutation.isPending ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                  Verifying…
                </>
              ) : (
                'Unlock demo'
              )}
            </Button>
          </form>
        </Card>
      </main>
    </div>
  )
}
