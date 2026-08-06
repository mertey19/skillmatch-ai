import { z } from 'zod'

import {
  CV_ACCEPTED_EXTENSIONS,
  JOB_ACCEPTED_EXTENSIONS,
  MAX_CV_FILE_BYTES,
  MAX_JOB_FILE_BYTES,
  MAX_JOB_TEXT_CHARS,
  MIN_JOB_TEXT_CHARS,
} from '@/lib/constants'
import { formatFileSize } from '@/lib/formatters'

function hasAllowedExtension(name: string, allowed: readonly string[]): boolean {
  const lower = name.toLowerCase()
  return allowed.some((extension) => lower.endsWith(extension))
}

/** Client-side validation mirrors the server; the server remains authoritative. */
const cvFileSchema = z
  .instanceof(File, { message: 'CV dosyası zorunludur.' })
  .refine((file) => file.size > 0, { message: 'Dosya boş görünüyor.' })
  .refine((file) => file.size <= MAX_CV_FILE_BYTES, {
    message: `CV dosyası en fazla ${formatFileSize(MAX_CV_FILE_BYTES)} olabilir.`,
  })
  .refine((file) => hasAllowedExtension(file.name, CV_ACCEPTED_EXTENSIONS), {
    message: 'Yalnızca PDF veya DOCX dosyası yükleyebilirsiniz.',
  })

const jobFileSchema = z
  .instanceof(File)
  .refine((file) => file.size > 0, { message: 'Dosya boş görünüyor.' })
  .refine((file) => file.size <= MAX_JOB_FILE_BYTES, {
    message: `İş ilanı dosyası en fazla ${formatFileSize(MAX_JOB_FILE_BYTES)} olabilir.`,
  })
  .refine((file) => hasAllowedExtension(file.name, JOB_ACCEPTED_EXTENSIONS), {
    message: 'Yalnızca PDF, DOCX veya TXT dosyası yükleyebilirsiniz.',
  })

export const analysisFormSchema = z
  .object({
    cvFile: cvFileSchema,
    jobFile: jobFileSchema.nullable().optional(),
    jobText: z
      .string()
      .max(MAX_JOB_TEXT_CHARS, {
        message: `İş ilanı metni en fazla ${MAX_JOB_TEXT_CHARS.toLocaleString('tr-TR')} karakter olabilir.`,
      })
      .optional()
      .default(''),
    languagePreference: z.enum(['auto', 'tr', 'en']).default('auto'),
    includeOptionalSkills: z.boolean().default(true),
  })
  .superRefine((values, context) => {
    const trimmed = values.jobText?.trim() ?? ''
    const hasFile = Boolean(values.jobFile)
    if (!hasFile && trimmed.length === 0) {
      context.addIssue({
        code: z.ZodIssueCode.custom,
        path: ['jobText'],
        message: 'İş ilanı metnini yapıştırın veya bir ilan dosyası yükleyin.',
      })
      return
    }
    if (!hasFile && trimmed.length < MIN_JOB_TEXT_CHARS) {
      context.addIssue({
        code: z.ZodIssueCode.custom,
        path: ['jobText'],
        message: `Anlamlı bir analiz için ilan metni en az ${MIN_JOB_TEXT_CHARS} karakter olmalı (şu an ${trimmed.length}).`,
      })
    }
  })

export type AnalysisFormValues = z.input<typeof analysisFormSchema>
export type AnalysisFormOutput = z.output<typeof analysisFormSchema>

export const analysisFormDefaults: AnalysisFormValues = {
  cvFile: undefined as unknown as File,
  jobFile: null,
  jobText: '',
  languagePreference: 'auto',
  includeOptionalSkills: true,
}
