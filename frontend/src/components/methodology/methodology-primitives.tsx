/**
 * Presentation primitives shared by the methodology sections: a formula block,
 * a horizontally scrollable table shell and the two list shapes the page uses.
 *
 * They sit in one file because none of them is longer than a handful of lines
 * and none of them is meaningful outside this page — the point is that the
 * markup exists once instead of once per section.
 */
import type { LucideIcon } from 'lucide-react'
import type { ReactNode } from 'react'

import { cn } from '@/lib/utils'

export interface FormulaProps {
  /** Monospace text; newlines are significant and rendered as written. */
  children: string
}

/** A formula block that scrolls sideways instead of wrapping its lines. */
export function Formula({ children }: FormulaProps) {
  return (
    <div className="overflow-x-auto">
      <pre className="w-max min-w-full rounded-md bg-muted p-3 font-mono text-xs leading-relaxed text-foreground">
        {children}
      </pre>
    </div>
  )
}

export interface DataTableProps {
  /** Screen-reader-only caption; every table on the page has one. */
  caption: string
  columns: string[]
  /** The `<tr>` rows — each section owns the shape of its own rows. */
  children: ReactNode
}

/** Table shell with the shared caption, header row and scroll container. */
export function DataTable({ caption, columns, children }: DataTableProps) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[34rem] text-left text-sm">
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr className="border-b border-border text-xs uppercase tracking-wide text-muted-foreground">
            {columns.map((column) => (
              <th key={column} scope="col" className="px-3 py-2 font-medium">
                {column}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  )
}

export interface IconListProps {
  items: string[]
  icon: LucideIcon
  /** Tailwind colour class for the icon, e.g. `text-success`. */
  iconClassName: string
}

/** Statement list where each item is marked with a coloured status icon. */
export function IconList({ items, icon: Icon, iconClassName }: IconListProps) {
  return (
    <ul className="space-y-2">
      {items.map((item) => (
        <li key={item} className="flex items-start gap-2">
          <Icon className={cn('mt-0.5 size-4 shrink-0', iconClassName)} aria-hidden="true" />
          <span>{item}</span>
        </li>
      ))}
    </ul>
  )
}

export interface ProseListProps {
  items: string[]
}

/** Plain bulleted caveat list rendered under a formula or a paragraph. */
export function ProseList({ items }: ProseListProps) {
  return (
    <ul className="list-disc space-y-1 pl-5 text-muted-foreground">
      {items.map((item) => (
        <li key={item}>{item}</li>
      ))}
    </ul>
  )
}
