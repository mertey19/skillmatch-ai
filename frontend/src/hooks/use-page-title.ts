import { useEffect } from 'react'

/** Suffix every route title carries, matching the `<title>` in `index.html`. */
export const APP_TITLE = 'CV Job Matcher'

/**
 * Set `document.title` for the lifetime of a route.
 *
 * Pages pass only their own name; the application name is appended here so the
 * suffix can never drift between routes. There is no state and no cleanup: the
 * next route sets the title again on mount, which avoids the flicker a
 * restore-on-unmount cleanup would cause during a route transition.
 */
export function usePageTitle(title: string): void {
  useEffect(() => {
    const trimmed = title.trim()
    document.title = trimmed.length > 0 ? `${trimmed} · ${APP_TITLE}` : APP_TITLE
  }, [title])
}
