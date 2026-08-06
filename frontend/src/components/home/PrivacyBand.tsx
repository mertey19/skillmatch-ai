import { ShieldCheck } from 'lucide-react'

import { PrivacyNotice } from '@/components/analysis/PrivacyNotice'
import { PRIVACY_POINTS } from '@/components/home/home-data'

/** The band renders the fixed `PRIVACY_POINTS` list from `home-data.ts`. */
export type PrivacyBandProps = Record<string, never>

/**
 * "Belgeleriniz sizde kalır": the data-handling promise, the shared
 * `PrivacyNotice` and the four concrete retention points.
 *
 * It is its own file so the privacy claims of the landing page live in one
 * reviewable place instead of being buried in the page composition.
 */
export function PrivacyBand(_props: PrivacyBandProps) {
  return (
    <section className="border-y border-border bg-muted/40" aria-labelledby="privacy-heading">
      <div className="container grid gap-8 py-14 sm:py-20 lg:grid-cols-2 lg:gap-14">
        <div>
          <h2 id="privacy-heading" className="text-2xl font-semibold tracking-tight sm:text-3xl">
            Belgeleriniz sizde kalır
          </h2>
          <p className="mt-3 text-base leading-relaxed text-muted-foreground">
            CV bir kişisel veri yığınıdır. Bu yüzden analiz, veriyi mümkün olan en kısa süre tutacak
            biçimde tasarlandı.
          </p>
          <PrivacyNotice className="mt-6" />
        </div>

        <ul className="space-y-3">
          {PRIVACY_POINTS.map((point) => (
            <li key={point} className="surface-card flex gap-3 p-4 text-sm leading-relaxed">
              <ShieldCheck className="mt-0.5 size-5 shrink-0 text-success" aria-hidden="true" />
              <span>{point}</span>
            </li>
          ))}
        </ul>
      </div>
    </section>
  )
}
