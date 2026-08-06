import { Settings2 } from 'lucide-react'

import { Label, Select, Switch } from '@/components/ui/primitives'
import { cn } from '@/lib/utils'
import type { LanguagePreference } from '@/types/api'

const LANGUAGE_FIELD_ID = 'language-preference'
const LANGUAGE_HINT_ID = 'language-preference-hint'
const OPTIONAL_SKILLS_FIELD_ID = 'include-optional-skills'
const OPTIONAL_SKILLS_HINT_ID = 'include-optional-skills-hint'

interface LanguageOption {
  value: LanguagePreference
  label: string
}

const LANGUAGE_OPTIONS: LanguageOption[] = [
  { value: 'auto', label: 'Otomatik' },
  { value: 'tr', label: 'Türkçe' },
  { value: 'en', label: 'İngilizce' },
]

function isLanguagePreference(value: string): value is LanguagePreference {
  return LANGUAGE_OPTIONS.some((option) => option.value === value)
}

export interface AnalysisOptionsFieldsProps {
  languagePreference: LanguagePreference
  onLanguagePreferenceChange: (value: LanguagePreference) => void
  includeOptionalSkills: boolean
  onIncludeOptionalSkillsChange: (checked: boolean) => void
  disabled?: boolean
  className?: string
}

export function AnalysisOptionsFields({
  languagePreference,
  onLanguagePreferenceChange,
  includeOptionalSkills,
  onIncludeOptionalSkillsChange,
  disabled,
  className,
}: AnalysisOptionsFieldsProps) {
  return (
    <fieldset
      data-testid="analysis-options-fields"
      className={cn('surface-card space-y-5 p-5 sm:p-6', className)}
      disabled={disabled}
    >
      <legend className="flex items-center gap-2 px-1 text-sm font-semibold text-foreground">
        <Settings2 className="size-4 text-primary" aria-hidden="true" />
        Analiz seçenekleri
      </legend>

      <div className="grid gap-5 sm:grid-cols-2 sm:items-start">
        <div className="space-y-2">
          <Label htmlFor={LANGUAGE_FIELD_ID}>Belge dili</Label>
          <Select
            id={LANGUAGE_FIELD_ID}
            value={languagePreference}
            aria-describedby={LANGUAGE_HINT_ID}
            onChange={(event) => {
              const next = event.target.value
              if (isLanguagePreference(next)) onLanguagePreferenceChange(next)
            }}
          >
            {LANGUAGE_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </Select>
          <p id={LANGUAGE_HINT_ID} className="text-xs leading-relaxed text-muted-foreground">
            Otomatik seçenekte dil, belgelerin içeriğinden tespit edilir. Karışık dilli bir CV
            yüklüyorsanız dili elle seçmek sonucu iyileştirebilir.
          </p>
        </div>

        <div className="space-y-2">
          <div className="flex items-start justify-between gap-4">
            <Label htmlFor={OPTIONAL_SKILLS_FIELD_ID}>
              Tercih edilen yetkinlikler dahil edilsin
            </Label>
            <Switch
              id={OPTIONAL_SKILLS_FIELD_ID}
              checked={includeOptionalSkills}
              onCheckedChange={onIncludeOptionalSkillsChange}
              aria-describedby={OPTIONAL_SKILLS_HINT_ID}
            />
          </div>
          <p id={OPTIONAL_SKILLS_HINT_ID} className="text-xs leading-relaxed text-muted-foreground">
            Açıkken ilanda tercih sebebi olarak geçen nitelikler de puanlanır ve raporda ayrı bir
            bölüm olarak gösterilir. Kapalıyken yalnızca zorunlu nitelikler değerlendirilir.
          </p>
        </div>
      </div>
    </fieldset>
  )
}
