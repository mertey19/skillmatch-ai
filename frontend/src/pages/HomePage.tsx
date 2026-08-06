import { ArrowRight } from 'lucide-react'
import { Link } from 'react-router-dom'

import { DemoScenarioSection } from '@/components/home/DemoScenarioSection'
import { FeatureGrid } from '@/components/home/FeatureGrid'
import { HomeHero } from '@/components/home/HomeHero'
import { HowItWorks } from '@/components/home/HowItWorks'
import { PrivacyBand } from '@/components/home/PrivacyBand'
import { Button } from '@/components/ui/button'
import { usePageTitle } from '@/hooks/use-page-title'
import { ROUTES } from '@/lib/constants'

export default function HomePage() {
  usePageTitle('Açıklanabilir CV / ilan uyum analizi')

  return (
    <>
      <HomeHero />

      <FeatureGrid />

      <HowItWorks />

      <DemoScenarioSection />

      <PrivacyBand />

      {/* ----------------------------------------------------- methodology */}
      <section className="container py-14 sm:py-20" aria-labelledby="methodology-heading">
        <div className="surface-card flex flex-col gap-6 p-6 sm:p-10 lg:flex-row lg:items-center lg:justify-between">
          <div className="max-w-2xl">
            <h2
              id="methodology-heading"
              className="text-xl font-semibold tracking-tight sm:text-2xl"
            >
              Yöntemi ve sınırlarını okumadan sonuca güvenmeyin
            </h2>
            <p className="mt-3 text-sm leading-relaxed text-muted-foreground sm:text-base">
              Kullanılan modeller, ağırlıklar, kalibrasyon, güven sistemi ve bilinen sınırlamalar
              metodoloji sayfasında açıkça yazılıdır. Bu araç bir işe alım kararı vermez; adayı
              elemez, sıralamaz ve bir insanın değerlendirmesinin yerine geçmez.
            </p>
          </div>
          <div className="flex shrink-0 flex-col gap-3 sm:flex-row lg:flex-col xl:flex-row">
            <Button asChild variant="outline">
              <Link to={ROUTES.methodology}>Metodoloji ve sınırlamalar</Link>
            </Button>
            <Button asChild>
              <Link to={ROUTES.analysis}>
                Analize Başla
                <ArrowRight aria-hidden="true" />
              </Link>
            </Button>
          </div>
        </div>
      </section>
    </>
  )
}

export { HomePage }
