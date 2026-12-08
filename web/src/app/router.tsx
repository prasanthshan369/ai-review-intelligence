import { createBrowserRouter } from 'react-router'
import { AppLayout } from '@/app/layout/AppLayout'
import { NotFoundPage } from '@/app/NotFoundPage'
import { RouteErrorPage } from '@/app/RouteErrorPage'
import { BrandSettingsPage } from '@/features/brands/BrandSettingsPage'
import { ResponsesPage } from '@/features/approvals/ResponsesPage'
import { ResultsPage } from '@/features/results/ResultsPage'
import { UploadPage } from '@/features/upload/UploadPage'

export const router = createBrowserRouter([
  {
    path: '/',
    element: <AppLayout />,
    errorElement: <RouteErrorPage />,
    children: [
      {
        errorElement: <RouteErrorPage />,
        children: [
          { index: true, element: <UploadPage /> },
          { path: 'results/:jobId', element: <ResultsPage /> },
          { path: 'responses', element: <ResponsesPage /> },
          { path: 'brands', element: <BrandSettingsPage /> },
          { path: '*', element: <NotFoundPage /> },
        ],
      },
    ],
  },
])
