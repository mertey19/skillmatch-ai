import { FEATURES } from '@/components/home/home-data'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'

/** The grid renders the fixed `FEATURES` table from `home-data.ts`. */
export type FeatureGridProps = Record<string, never>

/**
 * "Skorun arkasındaki her adım görünür": the six feature cards explaining what
 * the analysis produces.
 *
 * It is its own file so the card markup is written once and the copy stays in
 * the sibling data module rather than in JSX.
 */
export function FeatureGrid(_props: FeatureGridProps) {
  return (
    <section className="container py-14 sm:py-20" aria-labelledby="features-heading">
      <div className="max-w-2xl">
        <h2 id="features-heading" className="text-2xl font-semibold tracking-tight sm:text-3xl">
          Skorun arkasındaki her adım görünür
        </h2>
        <p className="mt-3 text-base leading-relaxed text-muted-foreground">
          Analiz, kapalı bir kutu üretmez. Her bileşen kendi puanını, ağırlığını, güvenini ve bu
          puana yol açan kanıtı taşır.
        </p>
      </div>

      <div className="mt-10 grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
        {FEATURES.map((feature) => (
          <Card key={feature.title} className="h-full">
            <CardHeader>
              <span className="grid size-11 place-items-center rounded-lg bg-accent text-accent-foreground">
                <feature.icon className="size-5" aria-hidden="true" />
              </span>
              <CardTitle as="h3" className="mt-2 text-base">
                {feature.title}
              </CardTitle>
            </CardHeader>
            <CardContent>
              <p className="text-sm leading-relaxed text-muted-foreground">{feature.description}</p>
            </CardContent>
          </Card>
        ))}
      </div>
    </section>
  )
}
