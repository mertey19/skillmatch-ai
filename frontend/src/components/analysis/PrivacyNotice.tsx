import { ShieldCheck } from 'lucide-react'

import { PRIVACY_NOTICE } from '@/lib/constants'
import { cn } from '@/lib/utils'

export interface PrivacyNoticeProps {
  /** `panel` for the form and the landing band, `inline` for tight footers. */
  variant?: 'inline' | 'panel'
  className?: string
}

export function PrivacyNotice({ variant = 'panel', className }: PrivacyNoticeProps) {
  if (variant === 'inline') {
    return (
      <p
        data-testid="privacy-notice"
        className={cn(
          'flex items-start gap-2 text-xs leading-relaxed text-muted-foreground',
          className,
        )}
      >
        <ShieldCheck className="mt-0.5 size-4 shrink-0 text-success" aria-hidden="true" />
        <span>{PRIVACY_NOTICE}</span>
      </p>
    )
  }

  return (
    <section
      aria-label="Gizlilik bilgilendirmesi"
      data-testid="privacy-notice"
      className={cn(
        'flex gap-3 rounded-lg border border-success/25 bg-success-soft p-4 text-sm text-navy-700',
        className,
      )}
    >
      <ShieldCheck className="mt-0.5 size-5 shrink-0 text-success" aria-hidden="true" />
      <div className="space-y-1">
        <p className="font-semibold leading-snug">Belgeleriniz sizde kalır</p>
        <p className="leading-relaxed">{PRIVACY_NOTICE}</p>
      </div>
    </section>
  )
}
