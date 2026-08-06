import { AlertTriangle, Home, RotateCcw } from 'lucide-react'
import { isRouteErrorResponse, Link, useRouteError } from 'react-router-dom'

import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { ROUTES } from '@/lib/constants'

/**
 * Router-level error boundary. It never renders a stack trace: the user gets a
 * short, actionable message and a way out.
 */
export function RouteError() {
  const error = useRouteError()

  let title = 'Bir şeyler ters gitti'
  let description =
    'Beklenmeyen bir hata oluştu. Sayfayı yenilemeyi veya ana sayfaya dönmeyi deneyin.'

  if (isRouteErrorResponse(error)) {
    if (error.status === 404) {
      title = 'Sayfa bulunamadı'
      description = 'Aradığınız sayfa taşınmış veya hiç var olmamış olabilir.'
    } else {
      title = `Hata ${error.status}`
      description = error.statusText || description
    }
  }

  return (
    <div className="container flex min-h-[60vh] items-center justify-center py-16">
      <Card className="w-full max-w-lg">
        <CardHeader className="items-start">
          <span className="grid size-11 place-items-center rounded-lg bg-danger-soft text-danger">
            <AlertTriangle className="size-5" aria-hidden="true" />
          </span>
          <CardTitle as="h2" className="text-xl">
            {title}
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-5">
          <p className="text-sm leading-relaxed text-muted-foreground">{description}</p>
          <div className="flex flex-wrap gap-3">
            <Button onClick={() => window.location.reload()} variant="outline">
              <RotateCcw aria-hidden="true" />
              Sayfayı yenile
            </Button>
            <Button asChild>
              <Link to={ROUTES.home}>
                <Home aria-hidden="true" />
                Ana sayfa
              </Link>
            </Button>
          </div>
        </CardContent>
      </Card>
    </div>
  )
}
