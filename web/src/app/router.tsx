import { createBrowserRouter } from 'react-router'
import { AppLayout } from '@/app/layout/AppLayout'
import { NotFoundPage } from '@/app/NotFoundPage'
import { RouteErrorPage } from '@/app/RouteErrorPage'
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
          {
            path: 'results',
            lazy: async () => {
              const { ResultsIndexPage } = await import('@/features/results/ResultsIndexPage')
              return { Component: ResultsIndexPage }
            },
          },
          {
            path: 'results/:jobId',
            lazy: async () => {
              const { ResultsPage } = await import('@/features/results/ResultsPage')
              return { Component: ResultsPage }
            },
          },
          {
            path: 'responses',
            lazy: async () => {
              const { ResponsesPage } = await import('@/features/approvals/ResponsesPage')
              return { Component: ResponsesPage }
            },
          },
          {
            path: 'brands',
            lazy: async () => {
              const { BrandSettingsPage } = await import('@/features/brands/BrandSettingsPage')
              return { Component: BrandSettingsPage }
            },
          },
          { path: '*', element: <NotFoundPage /> },
        ],
      },
    ],
  },
])
