import { Calculator } from 'lucide-react'

import { OVERALL_SCORE_FORMULA } from '@/components/methodology/methodology-data'
import { MethodologySection } from '@/components/methodology/MethodologySection'
import { Formula } from '@/components/methodology/methodology-primitives'

/**
 * Section 1: the weighted-sum formula behind the overall score, plus the
 * promise that the UI never recalculates it. Kept separate because it is the
 * one claim every other section refers back to.
 */
export function ScoreFormulaSection() {
  return (
    <MethodologySection id="formul" icon={Calculator}>
      <Formula>{OVERALL_SCORE_FORMULA}</Formula>
      <p>
        Ağırlıklar sunucu yapılandırmasından gelir. Toplamları 1,0 değilse uygulama açılışta hata
        verip durur; yani bozuk bir ağırlık kümesiyle skor üretilmesi mümkün değildir. Arayüz skoru
        asla yeniden hesaplamaz: her sayı motorun raporladığı değerdir.
      </p>
    </MethodologySection>
  )
}
