import { screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { SkillGroup } from '@/components/skills/SkillGroup'
import { SkillPill } from '@/components/skills/SkillPill'
import { buildSkillMatch } from '@/test/fixtures'
import { renderWithProviders } from '@/test/test-utils'

describe('SkillPill', () => {
  it('names the canonical skill for a matched requirement', () => {
    renderWithProviders(<SkillPill match={buildSkillMatch()} />)

    const pill = screen.getByTestId('skill-pill')
    expect(pill).toHaveTextContent('PostgreSQL')
    expect(pill).toHaveAttribute('data-status', 'matched')
    expect(pill).toHaveAttribute('data-tone', 'success')
  })

  it('marks a missing requirement distinctly from a matched one', () => {
    renderWithProviders(
      <SkillPill
        match={buildSkillMatch({
          canonical_skill: 'Kubernetes',
          job_skill: 'Kubernetes',
          cv_skill: null,
          status: 'missing',
          match_type: null,
          confidence: 0,
          evidence: null,
          evidence_kind: null,
          confidence_level: 'low',
        })}
      />,
    )

    const pill = screen.getByTestId('skill-pill')
    expect(pill).toHaveTextContent('Kubernetes')
    expect(pill).toHaveAttribute('data-status', 'missing')
    expect(pill).toHaveAttribute('data-tone', 'danger')
  })

  it('shows the confidence percentage when asked', () => {
    renderWithProviders(<SkillPill match={buildSkillMatch({ confidence: 0.94 })} showConfidence />)

    expect(screen.getByTestId('skill-pill')).toHaveTextContent('%94')
  })
})

describe('SkillGroup', () => {
  it('renders one pill per match and reports the count', () => {
    renderWithProviders(
      <SkillGroup
        title="Eşleşen zorunlu yetkinlikler"
        matches={[
          buildSkillMatch(),
          buildSkillMatch({ canonical_skill: 'Python', job_skill: 'Python' }),
        ]}
        tone="success"
        emptyText="Eşleşen zorunlu yetkinlik yok."
      />,
    )

    expect(screen.getByText('Eşleşen zorunlu yetkinlikler')).toBeInTheDocument()
    expect(screen.getAllByTestId('skill-pill')).toHaveLength(2)
    expect(screen.getByTestId('skill-group')).toHaveTextContent('2')
  })

  it('shows the empty state instead of an empty list', () => {
    renderWithProviders(
      <SkillGroup
        title="Eksik zorunlu yetkinlikler"
        matches={[]}
        tone="danger"
        emptyText="Eksik zorunlu yetkinlik bulunmuyor."
      />,
    )

    expect(screen.queryAllByTestId('skill-pill')).toHaveLength(0)
    expect(screen.getByText('Eksik zorunlu yetkinlik bulunmuyor.')).toBeInTheDocument()
  })
})
