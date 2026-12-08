import { useEffect, useId } from 'react'
import { X } from 'lucide-react'
import { cn } from '@/lib/cn'
import { Button } from './button'

const SURFACE_CLASSES = {
  white: 'bg-paper-white text-carbon',
  sky: 'bg-sky-wash text-carbon',
  lavender: 'bg-lavender text-carbon',
}

export function Dialog({
  open,
  onClose,
  title,
  description,
  surface = 'white',
  children,
  footer,
  className,
}) {
  const titleId = useId()
  const descriptionId = useId()
  const surfaceClass = SURFACE_CLASSES[surface] ?? SURFACE_CLASSES.white

  useEffect(() => {
    if (!open) {
      return undefined
    }
    function handleKeyDown(event) {
      if (event.key === 'Escape') {
        onClose?.()
      }
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [open, onClose])

  if (!open) {
    return null
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-carbon/50 backdrop-blur-xs p-4"
      onClick={(event) => {
        if (event.target === event.currentTarget) {
          onClose?.()
        }
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby={title ? titleId : undefined}
        aria-describedby={description ? descriptionId : undefined}
        className={cn(
          'w-full max-w-lg max-h-full overflow-y-auto rounded-card-lg border border-carbon p-6',
          surfaceClass,
          className,
        )}
      >
        <div className="flex items-start justify-between gap-4">
          <div className="space-y-1 text-left">
            {title ? (
              <h2 id={titleId} className="text-2xl font-bold leading-tight text-carbon">
                {title}
              </h2>
            ) : null}
            {description ? (
              <p id={descriptionId} className="text-sm font-medium text-carbon/75">
                {description}
              </p>
            ) : null}
          </div>
          <Button
            variant="secondary"
            size="icon"
            aria-label="關閉視窗"
            onClick={onClose}
          >
            <X className="size-4" aria-hidden="true" />
          </Button>
        </div>

        <div className="mt-5">{children}</div>

        {footer ? (
          <div className="mt-6 flex flex-wrap items-center justify-end gap-3">
            {footer}
          </div>
        ) : null}
      </div>
    </div>
  )
}
