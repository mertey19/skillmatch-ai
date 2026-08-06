import type { LucideIcon } from 'lucide-react'
import type { ReactNode } from 'react'

import {
  methodologySection,
  type MethodologySectionId,
} from '@/components/methodology/methodology-data'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'

export interface MethodologySectionProps {
  /** Anchor id; it also selects the heading and the description from the data module. */
  id: MethodologySectionId
  icon: LucideIcon
  children: ReactNode
}

/**
 * The card shell every numbered section of the methodology page shares:
 * anchor, icon, numbered heading, one-line description and the prose body.
 *
 * Its own file because fifteen sections would otherwise repeat this markup
 * fifteen times, and because the heading text comes from the same ordered list
 * that builds the table of contents.
 */
export function MethodologySection({ id, icon: Icon, children }: MethodologySectionProps) {
  const { heading, description } = methodologySection(id)

  return (
    <section id={id} aria-labelledby={`${id}-title`} className="scroll-mt-24">
      <Card>
        <CardHeader>
          <CardTitle as="h2" id={`${id}-title`} className="flex items-center gap-2 text-lg">
            <Icon className="size-5 shrink-0 text-primary" aria-hidden="true" />
            {heading}
          </CardTitle>
          <CardDescription>{description}</CardDescription>
        </CardHeader>
        <CardContent className="space-y-5 text-sm leading-relaxed">{children}</CardContent>
      </Card>
    </section>
  )
}
