import * as TooltipPrimitive from '@radix-ui/react-tooltip'
import * as React from 'react'

import { cn } from '@/lib/utils'

export const TooltipProvider = TooltipPrimitive.Provider
export const TooltipRoot = TooltipPrimitive.Root
export const TooltipTrigger = TooltipPrimitive.Trigger

export const TooltipContent = React.forwardRef<
  React.ElementRef<typeof TooltipPrimitive.Content>,
  React.ComponentPropsWithoutRef<typeof TooltipPrimitive.Content>
>(function TooltipContent({ className, sideOffset = 6, ...props }, ref) {
  return (
    <TooltipPrimitive.Portal>
      <TooltipPrimitive.Content
        ref={ref}
        sideOffset={sideOffset}
        className={cn(
          'z-50 max-w-xs rounded-md bg-navy-800 px-3 py-2 text-xs leading-relaxed text-white ' +
            'shadow-md animate-in fade-in-0 zoom-in-95',
          className,
        )}
        {...props}
      />
    </TooltipPrimitive.Portal>
  )
})

export interface InfoTooltipProps {
  label: string
  children: React.ReactNode
}

/**
 * Convenience wrapper. The trigger keeps an accessible name so the tooltip
 * content is reachable by keyboard and screen readers, not hover only.
 */
export function InfoTooltip({ label, children }: InfoTooltipProps) {
  return (
    <TooltipRoot>
      <TooltipTrigger asChild>
        <span
          tabIndex={0}
          role="button"
          aria-label={label}
          className="cursor-help underline decoration-dotted underline-offset-4"
        >
          {children}
        </span>
      </TooltipTrigger>
      <TooltipContent>{label}</TooltipContent>
    </TooltipRoot>
  )
}
