import { Compass, FileSearch, Home } from 'lucide-react'
import { Link } from 'react-router-dom'

import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader } from '@/components/ui/card'
import { usePageTitle } from '@/hooks/use-page-title'
import { ROUTES } from '@/lib/constants'

export default function NotFoundPage() {
  usePageTitle('Sayfa bulunamadı')

  return (
    <div className="container flex min-h-[60vh] items-center justify-center py-14">
      <Card className="w-full max-w-lg" data-testid="not-found-page">
        <CardHeader className="items-start">
          <span className="grid size-11 place-items-center rounded-lg bg-accent text-accent-foreground">
            <Compass className="size-5" aria-hidden="true" />
          </span>
          <p className="text-sm font-semibold tabular-nums text-muted-foreground">404</p>
          <h1 className="text-2xl font-semibold leading-tight tracking-tight">
            Bu sayfayı bulamadık
          </h1>
        </CardHeader>

        <CardContent className="space-y-6">
          <p className="text-sm leading-relaxed text-muted-foreground">
            Adres yanlış yazılmış olabilir. Analiz sonuçları da kalıcı değildir: geçerlilik süresi
            dolan bir sonuç bağlantısı artık çalışmaz.
          </p>

          <div className="flex flex-col gap-3 sm:flex-row">
            <Button asChild>
              <Link to={ROUTES.home}>
                <Home aria-hidden="true" />
                Ana sayfa
              </Link>
            </Button>
            <Button asChild variant="outline">
              <Link to={ROUTES.analysis}>
                <FileSearch aria-hidden="true" />
                Yeni analiz başlat
              </Link>
            </Button>
          </div>
        </CardContent>
      </Card>
    </div>
  )
}

export { NotFoundPage }
