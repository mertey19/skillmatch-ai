import { TriangleAlert } from 'lucide-react'

import { KNOWN_LIMITATIONS } from '@/components/methodology/methodology-data'
import { MethodologySection } from '@/components/methodology/MethodologySection'

/**
 * Section 13: the failure modes of the engine, each stated as a card rather
 * than a footnote. Its own file so the list stays easy to extend when a new
 * limitation is discovered.
 */
export function LimitationsSection() {
  return (
    <MethodologySection id="sinirlamalar" icon={TriangleAlert}>
      <ul className="space-y-3">
        {KNOWN_LIMITATIONS.map((limitation) => (
          <li key={limitation.title} className="rounded-lg border border-border p-4">
            <div className="flex items-start gap-2">
              <TriangleAlert className="mt-0.5 size-4 shrink-0 text-warning" aria-hidden="true" />
              <div>
                <h3 className="text-sm font-semibold">{limitation.title}</h3>
                <p className="mt-1 text-sm text-muted-foreground">{limitation.detail}</p>
              </div>
            </div>
          </li>
        ))}
      </ul>
    </MethodologySection>
  )
}
