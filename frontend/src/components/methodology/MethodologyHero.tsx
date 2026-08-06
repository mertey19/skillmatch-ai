import { Link } from 'react-router-dom'

import { METHODOLOGY_SECTIONS } from '@/components/methodology/methodology-data'
import { Button } from '@/components/ui/button'
import { ROUTES } from '@/lib/constants'

/**
 * Opening block of the methodology page: the eyebrow, the title, the lede, the
 * call to action and the table of contents that indexes the numbered sections.
 *
 * Its own file so the page below it is nothing but a list of sections, and so
 * the table of contents is built from the same ordered section list the
 * headings use — the numbering cannot drift.
 */
export function MethodologyHero() {
  return (
    <>
      <header className="max-w-3xl space-y-3">
        <p className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">
          Metodoloji
        </p>
        <h1 className="text-2xl font-semibold tracking-tight sm:text-3xl">
          Skor nasıl hesaplanıyor, neyi ölçmüyor?
        </h1>
        <p className="text-sm leading-relaxed text-muted-foreground">
          Bu sayfa, arayüzde gördüğünüz her sayının nereden geldiğini anlatır: hangi model, hangi
          ağırlık, hangi eşik ve hangi belirsizlik. Sistem bir işe alım karar aracı değildir; tek
          bir CV ile tek bir ilan arasındaki teknik uyumu ölçer.
        </p>
        <div className="flex flex-wrap gap-3">
          <Button asChild>
            <Link to={ROUTES.analysis}>Analize başla</Link>
          </Button>
        </div>
      </header>

      <nav aria-label="Sayfa içeriği" className="surface-card p-5">
        <h2 className="text-sm font-semibold">İçindekiler</h2>
        <ol className="mt-3 grid gap-x-6 gap-y-1.5 text-sm sm:grid-cols-2 lg:grid-cols-3">
          {METHODOLOGY_SECTIONS.map((section) => (
            <li key={section.id} className="flex gap-2">
              <span className="tabular-nums text-muted-foreground">{section.number}.</span>
              <a
                href={`#${section.id}`}
                className="rounded text-primary underline-offset-4 hover:underline"
              >
                {section.label}
              </a>
            </li>
          ))}
        </ol>
      </nav>
    </>
  )
}
