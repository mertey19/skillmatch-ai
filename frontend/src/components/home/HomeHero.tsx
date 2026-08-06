import { ArrowRight, Check, PlayCircle, Sparkles } from 'lucide-react'
import { Link } from 'react-router-dom'

import { HERO_OUTPUTS, SCORE_BAND_ROWS, TRUST_POINTS } from '@/components/home/home-data'
import { Button } from '@/components/ui/button'
import { ROUTES } from '@/lib/constants'

/**
 * The hero is entirely static: every string and every band comes from
 * `home-data.ts`, so the component takes no inputs.
 */
export type HomeHeroProps = Record<string, never>

/**
 * Landing hero: the headline, the two primary calls to action, the list of
 * what a report contains and the score band legend.
 *
 * It is its own file because it is the only full-bleed, inverted-colour band on
 * the page and it owns the page's single `<h1>`.
 */
export function HomeHero(_props: HomeHeroProps) {
  return (
    <section className="hero-gradient text-white" aria-labelledby="hero-heading">
      <div className="container py-16 sm:py-24 lg:py-28">
        <div className="grid items-center gap-12 lg:grid-cols-[minmax(0,1.05fr)_minmax(0,0.95fr)] lg:gap-16">
          <div className="animate-fade-up max-w-2xl">
            <p className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/10 px-3 py-1 text-xs font-medium text-white/90">
              <Sparkles className="size-3.5" aria-hidden="true" />
              Yerel NLP modelleriyle çalışan açık kaynak proje
            </p>

            <h1
              id="hero-heading"
              className="mt-6 text-[2rem] font-semibold leading-[1.12] tracking-tight sm:text-5xl lg:text-[3.25rem]"
            >
              CV&apos;nizin iş ilanıyla ne kadar eşleştiğini görün
            </h1>

            <p className="mt-5 max-w-xl text-base leading-relaxed text-navy-100 sm:text-lg">
              Skor tek bir sayıdan ibaret değil: yedi bileşene ayrılmış alt skorlar, eşleşen ve
              eksik yetkinlikler, kanıt ifadeleri ve güven düzeyleriyle birlikte, neden o puanı
              aldığınızı satır satır açıklıyoruz.
            </p>

            <div className="mt-8 flex flex-col gap-3 sm:flex-row sm:flex-wrap">
              <Button asChild size="lg" variant="inverse">
                <Link to={ROUTES.analysis}>
                  Analize Başla
                  <ArrowRight aria-hidden="true" />
                </Link>
              </Button>
              <Button
                asChild
                size="lg"
                variant="outline"
                className="border-white/25 bg-white/5 text-white hover:bg-white/15 hover:text-white"
              >
                <a href="#demo-senaryolari">
                  <PlayCircle aria-hidden="true" />
                  Demo analizi çalıştır
                </a>
              </Button>
            </div>

            <ul className="mt-9 flex flex-wrap items-center gap-x-6 gap-y-3 text-sm text-white/85">
              {TRUST_POINTS.map((point) => (
                <li key={point.label} className="flex items-center gap-2">
                  <point.icon className="size-4 shrink-0 text-white/70" aria-hidden="true" />
                  {point.label}
                </li>
              ))}
            </ul>
          </div>

          <div className="rounded-lg border border-white/10 bg-white/[0.06] p-6 shadow-card sm:p-7">
            <h2 className="text-xs font-semibold uppercase tracking-[0.14em] text-white/60">
              Analiz sonucunda ne alırsınız?
            </h2>

            <ul className="mt-5 space-y-3.5">
              {HERO_OUTPUTS.map((output) => (
                <li key={output} className="flex gap-3 text-sm leading-relaxed text-white/90">
                  <span
                    className="mt-0.5 grid size-5 shrink-0 place-items-center rounded-full bg-white/15"
                    aria-hidden="true"
                  >
                    <Check className="size-3" />
                  </span>
                  <span>{output}</span>
                </li>
              ))}
            </ul>

            <div className="mt-7 border-t border-white/10 pt-6">
              <p className="text-xs font-semibold uppercase tracking-[0.14em] text-white/60">
                Uyum bantları
              </p>
              <div
                className="mt-3 flex h-2 gap-0.5 overflow-hidden rounded-full"
                aria-hidden="true"
              >
                {SCORE_BAND_ROWS.map((band) => (
                  <span
                    key={band.level}
                    className="block"
                    style={{ flexGrow: band.span, backgroundColor: band.tone }}
                  />
                ))}
              </div>
              <ul className="mt-3.5 grid gap-x-6 gap-y-2 text-xs sm:grid-cols-2">
                {SCORE_BAND_ROWS.map((band) => (
                  <li key={band.level} className="flex items-center justify-between gap-3">
                    <span className="flex items-center gap-2 text-white/85">
                      <span
                        className="size-2 shrink-0 rounded-full"
                        style={{ backgroundColor: band.tone }}
                        aria-hidden="true"
                      />
                      {band.label}
                    </span>
                    <span className="tabular-nums text-white/60">
                      {band.min}–{band.max}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}
