import { STEPS } from '@/components/home/home-data'

/** The steps come from the fixed `STEPS` table in `home-data.ts`. */
export type HowItWorksProps = Record<string, never>

/**
 * "Nasıl çalışır?": the three ordered steps a visitor goes through, rendered as
 * a real `<ol>` so the ordering is conveyed to assistive technology.
 *
 * It is its own file because it is the only numbered list on the page and it
 * owns the muted full-width band it sits in.
 */
export function HowItWorks(_props: HowItWorksProps) {
  return (
    <section className="border-y border-border bg-muted/40" aria-labelledby="steps-heading">
      <div className="container py-14 sm:py-20">
        <h2 id="steps-heading" className="text-2xl font-semibold tracking-tight sm:text-3xl">
          Nasıl çalışır?
        </h2>
        <p className="mt-3 max-w-2xl text-base leading-relaxed text-muted-foreground">
          Üç adım, tek sayfa. Analiz süresince sunucu tarafında gerçekte hangi aşamada olunduğunu
          canlı olarak izleyebilirsiniz.
        </p>

        <ol className="mt-10 grid gap-6 md:grid-cols-3">
          {STEPS.map((step, index) => (
            <li key={step.title} className="surface-card flex h-full flex-col gap-3 p-6">
              <div className="flex items-center gap-3">
                <span className="grid size-9 shrink-0 place-items-center rounded-full bg-primary text-sm font-semibold text-primary-foreground">
                  {index + 1}
                </span>
                <step.icon className="size-5 text-primary" aria-hidden="true" />
              </div>
              <h3 className="text-base font-semibold leading-tight">{step.title}</h3>
              <p className="text-sm leading-relaxed text-muted-foreground">{step.description}</p>
            </li>
          ))}
        </ol>
      </div>
    </section>
  )
}
