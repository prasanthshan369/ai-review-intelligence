import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { RouterProvider } from 'react-router/dom'
import { AppProviders } from '@/app/providers'
import { router } from '@/app/router'
import { PasscodeGate } from '@/features/auth/PasscodeGate'
import '@/index.css'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <AppProviders>
      <PasscodeGate>
        <RouterProvider router={router} />
      </PasscodeGate>
    </AppProviders>
  </StrictMode>,
)
