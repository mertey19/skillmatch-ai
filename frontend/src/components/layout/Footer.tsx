import { Github, ShieldCheck } from 'lucide-react'
import { Link } from 'react-router-dom'

import { ROUTES } from '@/lib/constants'

export function Footer() {
  return (
    <footer className="mt-16 border-t border-border bg-muted/40">
      <div className="container flex flex-col gap-6 py-10 md:flex-row md:items-start md:justify-between">
        <div className="max-w-md space-y-2">
          <p className="text-sm font-semibold">CV Job Matcher</p>
          <p className="text-sm leading-relaxed text-muted-foreground">
            CV ve iş ilanı arasındaki uyumu yerel NLP modelleriyle, açıklanabilir alt skorlar
            üreterek analiz eder. Bir işe alım kararı aracı değildir.
          </p>
        </div>

        <div className="flex flex-col gap-2 text-sm">
          <p className="font-semibold">Bağlantılar</p>
          <Link to={ROUTES.methodology} className="text-muted-foreground hover:text-foreground">
            Metodoloji ve sınırlamalar
          </Link>
          <Link to={ROUTES.analysis} className="text-muted-foreground hover:text-foreground">
            Yeni analiz
          </Link>
          <a
            href="https://github.com/"
            target="_blank"
            rel="noreferrer noopener"
            className="inline-flex items-center gap-1.5 text-muted-foreground hover:text-foreground"
          >
            <Github className="size-4" aria-hidden="true" />
            Kaynak kod
          </a>
        </div>

        <div className="flex max-w-xs items-start gap-2.5 rounded-lg border border-success/25 bg-success-soft p-3">
          <ShieldCheck className="mt-0.5 size-5 shrink-0 text-success" aria-hidden="true" />
          <p className="text-xs leading-relaxed text-navy-700">
            Belgeleriniz yalnızca analiz süresince işlenir, kalıcı olarak saklanmaz ve kişisel
            bilgiler puanlamaya dahil edilmez.
          </p>
        </div>
      </div>
    </footer>
  )
}
