import { zodResolver } from '@hookform/resolvers/zod'
import { PlayCircle, Sparkles } from 'lucide-react'
import { Controller, useForm } from 'react-hook-form'
import { Link, useNavigate } from 'react-router-dom'

import { AnalysisErrorCard } from '@/components/analysis/AnalysisErrorCard'
import { AnalysisOptionsFields } from '@/components/analysis/AnalysisOptionsFields'
import { PrivacyNotice } from '@/components/analysis/PrivacyNotice'
import { Button } from '@/components/ui/button'
import { Progress } from '@/components/ui/progress'
import { CvUploadCard } from '@/components/upload/CvUploadCard'
import { JobInputCard } from '@/components/upload/JobInputCard'
import { useCreateAnalysis } from '@/features/analysis/hooks/use-analysis'
import {
  analysisFormDefaults,
  analysisFormSchema,
  type AnalysisFormValues,
} from '@/features/analysis/schemas/analysis-form'
import { usePageTitle } from '@/hooks/use-page-title'
import { ROUTES } from '@/lib/constants'
import { formatPercent } from '@/lib/formatters'

/** React Hook Form types an error entry loosely; only a string is displayable. */
function fieldMessage(error: { message?: unknown } | undefined): string | undefined {
  return typeof error?.message === 'string' ? error.message : undefined
}

export default function AnalysisPage() {
  usePageTitle('Yeni analiz')

  const navigate = useNavigate()
  const { uploadPercent, mutation } = useCreateAnalysis()

  const {
    control,
    formState: { errors, isValid },
    handleSubmit,
    setValue,
    watch,
  } = useForm<AnalysisFormValues>({
    resolver: zodResolver(analysisFormSchema),
    mode: 'onChange',
    defaultValues: analysisFormDefaults,
  })

  const isSubmitting = mutation.isPending
  const jobText = watch('jobText') ?? ''
  const jobFile = watch('jobFile') ?? null
  const languagePreference = watch('languagePreference') ?? 'auto'
  const includeOptionalSkills = watch('includeOptionalSkills') ?? true

  const onSubmit = handleSubmit(async (values) => {
    try {
      const created = await mutation.mutateAsync({
        cvFile: values.cvFile,
        jobFile: values.jobFile ?? null,
        jobText: values.jobText ?? null,
        languagePreference: values.languagePreference ?? 'auto',
        includeOptionalSkills: values.includeOptionalSkills ?? true,
      })
      void navigate(ROUTES.progress(created.analysis_id))
    } catch {
      // The failure is rendered from `mutation.error` by AnalysisErrorCard.
    }
  })

  const submitLabel = !isSubmitting
    ? 'Analizi başlat'
    : uploadPercent < 100
      ? `Yükleniyor… ${formatPercent(uploadPercent / 100)}`
      : 'Analiz başlatılıyor…'

  return (
    <div className="container py-10 sm:py-14">
      <header className="max-w-2xl">
        <h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">Yeni analiz</h1>
        <p className="mt-3 text-base leading-relaxed text-muted-foreground">
          CV&apos;nizi ve karşılaştırmak istediğiniz iş ilanını ekleyin. Analiz, ilandaki zorunlu ve
          tercih edilen nitelikleri CV&apos;nizdeki kanıtlarla eşleştirip açıklanabilir bir uyum
          skoru üretir.
        </p>
      </header>

      <form onSubmit={onSubmit} noValidate className="mt-8 space-y-8" aria-label="Analiz formu">
        <div className="grid gap-6 lg:grid-cols-2">
          <Controller
            control={control}
            name="cvFile"
            render={({ field, fieldState }) => (
              <CvUploadCard
                file={field.value ?? null}
                onFileChange={(file) => field.onChange(file)}
                error={fieldMessage(fieldState.error)}
                disabled={isSubmitting}
              />
            )}
          />

          <JobInputCard
            text={jobText}
            onTextChange={(value) =>
              setValue('jobText', value, { shouldValidate: true, shouldDirty: true })
            }
            file={jobFile}
            onFileChange={(file) =>
              setValue('jobFile', file, { shouldValidate: true, shouldDirty: true })
            }
            textError={fieldMessage(errors.jobText)}
            fileError={fieldMessage(errors.jobFile)}
            disabled={isSubmitting}
          />
        </div>

        <PrivacyNotice />

        <AnalysisOptionsFields
          languagePreference={languagePreference}
          onLanguagePreferenceChange={(value) =>
            setValue('languagePreference', value, { shouldValidate: true, shouldDirty: true })
          }
          includeOptionalSkills={includeOptionalSkills}
          onIncludeOptionalSkillsChange={(checked) =>
            setValue('includeOptionalSkills', checked, { shouldValidate: true, shouldDirty: true })
          }
          disabled={isSubmitting}
        />

        {mutation.error && (
          <AnalysisErrorCard error={mutation.error} onRetry={() => mutation.reset()} />
        )}

        <div className="surface-card space-y-4 p-5 sm:p-6">
          <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
            <p className="max-w-md text-sm leading-relaxed text-muted-foreground">
              Gönderdiğinizde analiz sıraya alınır ve gerçek ilerleme durumunu gösteren sayfaya
              yönlendirilirsiniz.
            </p>
            <Button
              type="submit"
              size="lg"
              className="sm:min-w-56"
              loading={isSubmitting}
              disabled={!isValid || isSubmitting}
              data-testid="analysis-submit"
            >
              {!isSubmitting && <PlayCircle aria-hidden="true" />}
              {submitLabel}
            </Button>
          </div>

          {isSubmitting && (
            <div className="space-y-1.5">
              <Progress
                value={uploadPercent}
                aria-label="Dosya yükleme ilerlemesi"
                data-testid="upload-progress"
              />
              <p className="text-xs tabular-nums text-muted-foreground">
                Belgeler yükleniyor: {formatPercent(uploadPercent / 100)}
              </p>
            </div>
          )}
        </div>
      </form>

      <aside
        className="surface-card mt-8 flex flex-col gap-4 p-5 sm:flex-row sm:items-center sm:justify-between sm:p-6"
        aria-label="Örnek senaryolar"
      >
        <div className="flex gap-3">
          <Sparkles className="mt-0.5 size-5 shrink-0 text-primary" aria-hidden="true" />
          <div>
            <p className="text-sm font-semibold">Elinizde uygun bir dosya yok mu?</p>
            <p className="mt-1 text-sm leading-relaxed text-muted-foreground">
              Kurgusal CV ve ilan metinlerinden oluşan hazır senaryolarla aynı analizi
              çalıştırabilirsiniz.
            </p>
          </div>
        </div>
        <Button asChild variant="outline" className="shrink-0">
          <Link to={{ pathname: ROUTES.home, hash: '#demo-senaryolari' }}>
            <PlayCircle aria-hidden="true" />
            Örnek senaryo ile dene
          </Link>
        </Button>
      </aside>
    </div>
  )
}

export { AnalysisPage }
