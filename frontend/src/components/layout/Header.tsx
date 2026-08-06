import { Menu, ScanSearch, X } from 'lucide-react'
import { useState } from 'react'
import { NavLink, Link } from 'react-router-dom'

import { Button } from '@/components/ui/button'
import { ROUTES } from '@/lib/constants'
import { cn } from '@/lib/utils'

interface NavItem {
  to: string
  label: string
}

const NAV_ITEMS: NavItem[] = [
  { to: ROUTES.home, label: 'Ana Sayfa' },
  { to: ROUTES.analysis, label: 'Analiz' },
  { to: ROUTES.methodology, label: 'Metodoloji' },
]

export function Header() {
  const [mobileOpen, setMobileOpen] = useState(false)

  return (
    <header className="sticky top-0 z-40 border-b border-border/70 bg-background/85 backdrop-blur">
      <div className="container flex h-16 items-center justify-between gap-4">
        <Link
          to={ROUTES.home}
          className="flex items-center gap-2.5 rounded-md font-semibold tracking-tight"
        >
          <span className="grid size-9 place-items-center rounded-lg bg-primary text-primary-foreground">
            <ScanSearch className="size-5" aria-hidden="true" />
          </span>
          <span className="text-[15px] leading-tight">
            CV&nbsp;Job&nbsp;Matcher
            <span className="block text-[11px] font-normal text-muted-foreground">
              Açıklanabilir uyum analizi
            </span>
          </span>
        </Link>

        <nav aria-label="Ana menü" className="hidden items-center gap-1 md:flex">
          {NAV_ITEMS.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === ROUTES.home}
              className={({ isActive }) =>
                cn(
                  'rounded-md px-3 py-2 text-sm font-medium transition-colors',
                  isActive
                    ? 'bg-accent text-accent-foreground'
                    : 'text-muted-foreground hover:bg-muted hover:text-foreground',
                )
              }
            >
              {item.label}
            </NavLink>
          ))}
        </nav>

        <div className="hidden md:block">
          <Button asChild size="sm">
            <Link to={ROUTES.analysis}>Analize Başla</Link>
          </Button>
        </div>

        <Button
          variant="ghost"
          size="icon"
          className="md:hidden"
          aria-expanded={mobileOpen}
          aria-controls="mobile-nav"
          aria-label={mobileOpen ? 'Menüyü kapat' : 'Menüyü aç'}
          onClick={() => setMobileOpen((open) => !open)}
        >
          {mobileOpen ? <X aria-hidden="true" /> : <Menu aria-hidden="true" />}
        </Button>
      </div>

      {mobileOpen && (
        <nav
          id="mobile-nav"
          aria-label="Mobil menü"
          className="border-t border-border bg-background md:hidden"
        >
          <div className="container flex flex-col gap-1 py-3">
            {NAV_ITEMS.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.to === ROUTES.home}
                onClick={() => setMobileOpen(false)}
                className={({ isActive }) =>
                  cn(
                    'rounded-md px-3 py-2.5 text-sm font-medium',
                    isActive
                      ? 'bg-accent text-accent-foreground'
                      : 'text-foreground hover:bg-muted',
                  )
                }
              >
                {item.label}
              </NavLink>
            ))}
            <Button asChild className="mt-2">
              <Link to={ROUTES.analysis} onClick={() => setMobileOpen(false)}>
                Analize Başla
              </Link>
            </Button>
          </div>
        </nav>
      )}
    </header>
  )
}
