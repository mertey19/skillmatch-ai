import { Ban, CheckCircle2, ShieldCheck } from 'lucide-react'

import { ETHICAL_PRINCIPLES, NOT_DECIDED } from '@/components/methodology/methodology-data'
import { MethodologySection } from '@/components/methodology/MethodologySection'
import { IconList } from '@/components/methodology/methodology-primitives'

/**
 * Sections 11 and 12: the principles the product holds itself to, and the
 * decisions it refuses to make.
 *
 * One file because they are the same statement from both sides — what the
 * score is allowed to do, and what it is not.
 */
export function EthicsSection() {
  return (
    <>
      <MethodologySection id="etik" icon={ShieldCheck}>
        <IconList items={ETHICAL_PRINCIPLES} icon={CheckCircle2} iconClassName="text-success" />
      </MethodologySection>

      <MethodologySection id="karar-vermez" icon={Ban}>
        <IconList items={NOT_DECIDED} icon={Ban} iconClassName="text-danger" />
      </MethodologySection>
    </>
  )
}
