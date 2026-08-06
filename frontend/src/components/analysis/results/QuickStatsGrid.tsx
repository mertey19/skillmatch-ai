import {
  ArrowRight,
  BriefcaseBusiness,
  CheckCircle2,
  FolderGit2,
  GraduationCap,
  ListChecks,
  type LucideIcon,
} from 'lucide-react'
import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'

import {
  EDUCATION_VERDICT_TONES,
  EXPERIENCE_VERDICT_TONES,
  educationStatRows,
  experienceStatRows,
  keywordStatRows,
  projectDisplayName,
  projectStatRows,
  projectTechnologiesText,
  type StatRow,
  type VerdictTone,
} from '@/components/analysis/results/quick-stats-data'
import { ExperienceComparisonChart } from '@/components/charts/ExperienceComparisonChart'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Alert } from '@/components/ui/primitives'
import { Progress } from '@/components/ui/progress'
import { ROUTES } from '@/lib/constants'
import { educationVerdictLabel, experienceVerdictLabel, formatPercent } from '@/lib/formatters'
import type {
  EducationMatchResult,
  ExperienceMatchResult,
  KeywordCoverageResult,
  ProjectRelevanceResult,
} from '@/types/api'

interface StatListProps {
  rows: StatRow[]
}

function StatList({ rows }: StatListProps) {
  return (
    <dl className="grid gap-x-6 gap-y-2 sm:grid-cols-2">
      {rows.map((row) => (
        <div key={row.term} className="min-w-0">
          <dt className="text-xs uppercase tracking-wide text-muted-foreground">{row.term}</dt>
          <dd className="text-sm font-medium">{row.value}</dd>
        </div>
      ))}
    </dl>
  )
}

interface StatCardProps {
  id: string
  title: string
  description: string
  Icon: LucideIcon
  badge?: { label: string; tone: VerdictTone }
  children: ReactNode
}

function StatCard({ id, title, description, Icon, badge, children }: StatCardProps) {
  return (
    <Card className="h-full" data-testid={`result-stat-${id}`}>
      <CardHeader>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="space-y-1.5">
            <CardTitle as="h3" className="flex items-center gap-2">
              <Icon className="size-4 shrink-0 text-primary" aria-hidden="true" />
              {title}
            </CardTitle>
            <CardDescription>{description}</CardDescription>
          </div>
          {badge && (
            <Badge variant={badge.tone.variant}>
              <badge.tone.Icon aria-hidden="true" />
              {badge.label}
            </Badge>
          )}
        </div>
      </CardHeader>
      <CardContent className="space-y-4">{children}</CardContent>
    </Card>
  )
}

interface ExperienceCardProps {
  experience: ExperienceMatchResult
}

function ExperienceCard({ experience }: ExperienceCardProps) {
  return (
    <StatCard
      id="experience"
      title="Deneyim uyumu"
      description="İlanın istediği süre ile CV’den çıkarılan süre karşılaştırması."
      Icon={BriefcaseBusiness}
      badge={{
        label: experienceVerdictLabel(experience.verdict),
        tone: EXPERIENCE_VERDICT_TONES[experience.verdict],
      }}
    >
      <StatList rows={experienceStatRows(experience)} />
      <ExperienceComparisonChart experience={experience} />
      <p className="text-sm leading-relaxed text-muted-foreground">{experience.explanation}</p>
    </StatCard>
  )
}

interface EducationCardProps {
  education: EducationMatchResult
}

function EducationCard({ education }: EducationCardProps) {
  return (
    <StatCard
      id="education"
      title="Eğitim uyumu"
      description="Yalnızca ilanın eğitim gereksinimi üzerinden; okul adı ve sıralama kullanılmaz."
      Icon={GraduationCap}
      badge={{
        label: educationVerdictLabel(education.verdict),
        tone: EDUCATION_VERDICT_TONES[education.verdict],
      }}
    >
      <StatList rows={educationStatRows(education)} />
      <p className="text-sm leading-relaxed text-muted-foreground">{education.explanation}</p>
    </StatCard>
  )
}

interface KeywordCardProps {
  keywords: KeywordCoverageResult
  analysisId: string
}

function KeywordCard({ keywords, analysisId }: KeywordCardProps) {
  return (
    <StatCard
      id="keywords"
      title="Anahtar kelime kapsamı"
      description="İlana özgü, beceri olmayan terimlerin CV’de doğal biçimde geçme oranı."
      Icon={ListChecks}
    >
      <div className="space-y-2">
        <div className="flex items-baseline justify-between gap-3">
          <span className="text-sm text-muted-foreground">Kapsama oranı</span>
          <span className="text-lg font-semibold tabular-nums">
            {formatPercent(keywords.coverage_ratio)}
          </span>
        </div>
        <Progress
          value={keywords.coverage_ratio * 100}
          aria-label={`Anahtar kelime kapsama oranı: ${formatPercent(keywords.coverage_ratio)}`}
        />
      </div>
      <StatList rows={keywordStatRows(keywords)} />
      <Button asChild variant="link" size="sm" className="h-auto p-0">
        <Link to={ROUTES.comparison(analysisId)}>
          Terimlerin tam listesini karşılaştırma sayfasında görün
          <ArrowRight aria-hidden="true" />
        </Link>
      </Button>
    </StatCard>
  )
}

interface ProjectCardProps {
  projects: ProjectRelevanceResult
}

function ProjectCard({ projects }: ProjectCardProps) {
  if (!projects.has_projects) {
    return (
      <StatCard
        id="projects"
        title="Proje uygunluğu"
        description="CV’deki projelerin ilan sorumluluklarıyla örtüşmesi."
        Icon={FolderGit2}
      >
        <Alert variant="muted" title="CV’de proje bölümü tespit edilemedi">
          <p>
            Proje bölümü bulunamadığı için bu bileşen puanlamaya dahil edilmedi; ağırlığı veri
            bulunan bileşenlere dağıtıldı. Sıfır puan verilmedi.
          </p>
        </Alert>
      </StatCard>
    )
  }

  return (
    <StatCard
      id="projects"
      title="Proje uygunluğu"
      description="CV’deki projelerin ilan sorumluluklarıyla örtüşmesi."
      Icon={FolderGit2}
    >
      <StatList rows={projectStatRows(projects)} />
      {projects.items.length > 0 && (
        <ul className="space-y-2">
          {projects.items.map((item, index) => (
            <li
              key={`${item.project_name ?? 'proje'}-${index}`}
              className="rounded-lg border border-border p-3"
            >
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <p className="text-sm font-medium">{projectDisplayName(item)}</p>
                <span className="text-xs tabular-nums text-muted-foreground">
                  Benzerlik {formatPercent(item.similarity)}
                </span>
              </div>
              <p className="mt-1 text-xs text-muted-foreground">{projectTechnologiesText(item)}</p>
              {item.has_quantified_outcome && (
                <Badge variant="success" size="sm" className="mt-2">
                  <CheckCircle2 aria-hidden="true" />
                  Ölçülebilir sonuç içeriyor
                </Badge>
              )}
            </li>
          ))}
        </ul>
      )}
    </StatCard>
  )
}

export interface QuickStatsGridProps {
  analysisId: string
  experience: ExperienceMatchResult
  education: EducationMatchResult
  keywords: KeywordCoverageResult
  projects: ProjectRelevanceResult
}

/**
 * The "Bileşen ayrıntıları" section: the experience, education, keyword and
 * project cards that show where each component score came from.
 *
 * The four cards share one file because they are one grid with one shared card
 * shell; splitting them further would duplicate that shell four times.
 */
export function QuickStatsGrid({
  analysisId,
  experience,
  education,
  keywords,
  projects,
}: QuickStatsGridProps) {
  return (
    <section className="space-y-4" aria-labelledby="detail-cards-title">
      <div className="space-y-1">
        <h2 id="detail-cards-title" className="text-xl font-semibold">
          Bileşen ayrıntıları
        </h2>
        <p className="text-sm text-muted-foreground">
          Deneyim, eğitim, anahtar kelime ve proje bileşenlerinin ölçüm kaynakları.
        </p>
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <ExperienceCard experience={experience} />
        <EducationCard education={education} />
        <KeywordCard keywords={keywords} analysisId={analysisId} />
        <ProjectCard projects={projects} />
      </div>
    </section>
  )
}
