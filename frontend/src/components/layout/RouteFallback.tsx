import { Skeleton } from '@/components/ui/primitives'

/** Shown while a lazily loaded route chunk is still downloading. */
export function RouteFallback() {
  return (
    <div className="container py-16" role="status" aria-label="Sayfa yükleniyor">
      <div className="space-y-4">
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-4 w-full max-w-xl" />
        <Skeleton className="h-4 w-full max-w-md" />
        <div className="grid gap-4 pt-6 sm:grid-cols-2 lg:grid-cols-3">
          <Skeleton className="h-40" />
          <Skeleton className="h-40" />
          <Skeleton className="h-40" />
        </div>
      </div>
      <span className="sr-only">Yükleniyor…</span>
    </div>
  )
}
