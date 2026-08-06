import { CalibrationSection } from '@/components/methodology/CalibrationSection'
import { EmbeddingSection } from '@/components/methodology/EmbeddingSection'
import { EthicsSection } from '@/components/methodology/EthicsSection'
import { EvaluationMetricsSection } from '@/components/methodology/EvaluationMetricsSection'
import { LimitationsSection } from '@/components/methodology/LimitationsSection'
import { MethodologyHero } from '@/components/methodology/MethodologyHero'
import { PrivacySection } from '@/components/methodology/PrivacySection'
import { ScoreBandsSection } from '@/components/methodology/ScoreBandsSection'
import { ScoreFormulaSection } from '@/components/methodology/ScoreFormulaSection'
import { ScoringWeightsSection } from '@/components/methodology/ScoringWeightsSection'
import { ServiceStatusSection } from '@/components/methodology/ServiceStatusSection'
import { SkillMatchingSection } from '@/components/methodology/SkillMatchingSection'
import { UncertaintySection } from '@/components/methodology/UncertaintySection'
import { useReadiness } from '@/features/analysis/hooks/use-analysis'
import { usePageTitle } from '@/hooks/use-page-title'

/**
 * Documentation of how the score is produced, in the same order as the table
 * of contents. The page owns only the title, the readiness query and the
 * order of the sections — every section owns its own content.
 */
export function MethodologyPage() {
  usePageTitle('Metodoloji')
  const readiness = useReadiness()

  return (
    <div className="container space-y-8 py-10 sm:py-14">
      <MethodologyHero />

      <div className="animate-fade-up space-y-6">
        <ScoreFormulaSection />
        <EmbeddingSection />
        <SkillMatchingSection />
        <ScoringWeightsSection />
        <CalibrationSection />
        <UncertaintySection />
        <ScoreBandsSection />
        <PrivacySection />
        <EthicsSection />
        <LimitationsSection />
        <EvaluationMetricsSection />
        <ServiceStatusSection query={readiness} />
      </div>
    </div>
  )
}

export default MethodologyPage
