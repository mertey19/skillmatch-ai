import {
  SKILL_TONE_ICONS,
  SKILL_TONE_TEXT_CLASSES,
  jobSkillText,
  requirementLevelLabel,
  skillDisplayName,
  skillMatchTone,
  skillStatusText,
} from '@/components/skills/skill-display'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Alert } from '@/components/ui/primitives'
import { confidenceLabel, formatConfidence, matchTypeLabel } from '@/lib/formatters'
import { cn } from '@/lib/utils'
import type { SkillMatch, SkillMatchReport } from '@/types/api'

export interface SkillComparisonTableProps {
  report: SkillMatchReport
}

const COLUMNS = [
  'Yetkinlik',
  'İlandaki ifade',
  'CV’deki ifade',
  'Durum',
  'Eşleşme türü',
  'Güven',
] as const

const NOT_DETECTED = 'Tespit edilemedi'
const NOT_IN_POSTING = 'İlanda geçmiyor'

/** Required first, then preferred, then the CV's extra strengths. */
function collectRows(report: SkillMatchReport): SkillMatch[] {
  return [
    ...report.matched_required,
    ...report.partial_required,
    ...report.missing_required,
    ...report.matched_preferred,
    ...report.partial_preferred,
    ...report.missing_preferred,
    ...report.additional_cv_skills,
  ]
}

function rowKey(match: SkillMatch, index: number): string {
  return `${match.requirement_level}-${match.status}-${match.canonical_skill}-${index}`
}

function StatusCell({ match }: { match: SkillMatch }) {
  const tone = skillMatchTone(match)
  const Icon = SKILL_TONE_ICONS[tone]
  return (
    <span
      className={cn('inline-flex items-center gap-1.5 font-medium', SKILL_TONE_TEXT_CLASSES[tone])}
    >
      <Icon className="size-4 shrink-0" aria-hidden="true" />
      {skillStatusText(match)}
    </span>
  )
}

/**
 * The full requirement-by-requirement comparison.
 *
 * A six-column table is unreadable on a phone, so below `md` the exact same
 * rows are rendered as stacked cards instead of being scrolled sideways.
 */
export function SkillComparisonTable({ report }: SkillComparisonTableProps) {
  const rows = collectRows(report)

  return (
    <Card data-testid="skill-comparison-table">
      <CardHeader>
        <CardTitle as="h2">Yetkinlik karşılaştırması</CardTitle>
        <CardDescription>
          İlanda geçen her yetkinliğin CV’deki karşılığı, eşleşmenin nasıl kurulduğu ve ölçülen
          güven düzeyi.
        </CardDescription>
      </CardHeader>
      <CardContent>
        {rows.length === 0 ? (
          <Alert variant="muted" title="Karşılaştırılacak yetkinlik bulunamadı">
            <p>
              İlan metninden yetkinlik çıkarılamadı. Daha ayrıntılı bir ilan metniyle analizi
              tekrarlayabilirsiniz.
            </p>
          </Alert>
        ) : (
          <>
            {/* Desktop: real table semantics. */}
            <div className="hidden overflow-x-auto md:block">
              <table className="w-full min-w-[46rem] text-left text-sm">
                <caption className="sr-only">
                  İlandaki yetkinliklerin CV karşılıkları, eşleşme durumu, eşleşme türü ve güven
                  değerleri.
                </caption>
                <thead>
                  <tr className="border-b border-border text-xs uppercase tracking-wide text-muted-foreground">
                    {COLUMNS.map((column) => (
                      <th key={column} scope="col" className="px-3 py-2 font-medium">
                        {column}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {rows.map((match, index) => (
                    <tr
                      key={rowKey(match, index)}
                      className="border-b border-border/70 align-top last:border-b-0"
                    >
                      <th scope="row" className="px-3 py-3 text-left font-medium">
                        <span className="block">{skillDisplayName(match)}</span>
                        <Badge variant="muted" size="sm" className="mt-1">
                          {requirementLevelLabel(match.requirement_level)}
                        </Badge>
                      </th>
                      <td className="px-3 py-3 text-muted-foreground">
                        {jobSkillText(match) ?? <span className="italic">{NOT_IN_POSTING}</span>}
                      </td>
                      <td className="px-3 py-3 text-muted-foreground">
                        {match.cv_skill ?? <span className="italic">{NOT_DETECTED}</span>}
                      </td>
                      <td className="px-3 py-3">
                        <StatusCell match={match} />
                      </td>
                      <td className="px-3 py-3 text-muted-foreground">
                        {matchTypeLabel(match.match_type)}
                      </td>
                      <td className="px-3 py-3">
                        <span className="tabular-nums">{formatConfidence(match.confidence)}</span>
                        <span className="block text-xs text-muted-foreground">
                          {confidenceLabel(match.confidence_level)}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {/* Mobile: the same data as stacked two-column cards. */}
            <ul className="space-y-3 md:hidden">
              {rows.map((match, index) => (
                <li
                  key={rowKey(match, index)}
                  className="rounded-lg border border-border p-3"
                  data-testid="skill-comparison-row"
                >
                  <div className="flex items-start justify-between gap-2">
                    <p className="font-medium">{skillDisplayName(match)}</p>
                    <Badge variant="muted" size="sm">
                      {requirementLevelLabel(match.requirement_level)}
                    </Badge>
                  </div>
                  <div className="mt-2">
                    <StatusCell match={match} />
                  </div>
                  <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-2 text-xs">
                    <dt className="text-muted-foreground">İlandaki ifade</dt>
                    <dd>
                      {jobSkillText(match) ?? <span className="italic">{NOT_IN_POSTING}</span>}
                    </dd>
                    <dt className="text-muted-foreground">CV’deki ifade</dt>
                    <dd>{match.cv_skill ?? <span className="italic">{NOT_DETECTED}</span>}</dd>
                    <dt className="text-muted-foreground">Eşleşme türü</dt>
                    <dd>{matchTypeLabel(match.match_type)}</dd>
                    <dt className="text-muted-foreground">Güven</dt>
                    <dd className="tabular-nums">
                      {formatConfidence(match.confidence)} ·{' '}
                      {confidenceLabel(match.confidence_level)}
                    </dd>
                  </dl>
                </li>
              ))}
            </ul>
          </>
        )}
      </CardContent>
    </Card>
  )
}
