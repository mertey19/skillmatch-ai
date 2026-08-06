import { lazy, Suspense, type ReactNode } from 'react'
import { createBrowserRouter, type RouteObject } from 'react-router-dom'

import { RootLayout } from '@/components/layout/RootLayout'
import { RouteError } from '@/components/layout/RouteError'
import { RouteFallback } from '@/components/layout/RouteFallback'

/**
 * Route-based code splitting: the landing page must not pay for Recharts or
 * for the analysis dashboards.
 */
const HomePage = lazy(() => import('@/pages/HomePage'))
const AnalysisPage = lazy(() => import('@/pages/AnalysisPage'))
const ProgressPage = lazy(() => import('@/pages/ProgressPage'))
const ResultsPage = lazy(() => import('@/pages/ResultsPage'))
const ComparisonPage = lazy(() => import('@/pages/ComparisonPage'))
const RecommendationsPage = lazy(() => import('@/pages/RecommendationsPage'))
const MethodologyPage = lazy(() => import('@/pages/MethodologyPage'))
const NotFoundPage = lazy(() => import('@/pages/NotFoundPage'))

function withSuspense(element: ReactNode): ReactNode {
  return <Suspense fallback={<RouteFallback />}>{element}</Suspense>
}

export const routes: RouteObject[] = [
  {
    path: '/',
    element: <RootLayout />,
    errorElement: <RouteError />,
    children: [
      { index: true, element: withSuspense(<HomePage />) },
      { path: 'analiz', element: withSuspense(<AnalysisPage />) },
      { path: 'analiz/:analysisId/durum', element: withSuspense(<ProgressPage />) },
      { path: 'analiz/:analysisId/sonuc', element: withSuspense(<ResultsPage />) },
      { path: 'analiz/:analysisId/karsilastirma', element: withSuspense(<ComparisonPage />) },
      { path: 'analiz/:analysisId/oneriler', element: withSuspense(<RecommendationsPage />) },
      { path: 'metodoloji', element: withSuspense(<MethodologyPage />) },
      { path: '*', element: withSuspense(<NotFoundPage />) },
    ],
  },
]

export const router = createBrowserRouter(routes)
