import { useId } from 'react'
import { cn } from '@/lib/cn'

const RADIUS_CLASSES = {
  card: 'rounded-card',
  pill: 'rounded-full',
}

export function Input({
  id,
  label,
  hint,
  error,
  suffix,
  radius = 'card',
  disabled = false,
  className,
  inputClassName,
  ...rest
}) {
  const autoId = useId()
  const inputId = id ?? autoId
  const messageId = error || hint ? `${inputId}-message` : undefined
  const radiusClass = RADIUS_CLASSES[radius] ?? RADIUS_CLASSES.card

  return (
    <div className={cn('flex flex-col gap-1.5 text-left', className)}>
      {label ? (
        <label
          htmlFor={inputId}
          className="text-sm font-bold tracking-wide text-carbon"
        >
          {label}
        </label>
      ) : null}

      <div
        className={cn(
          'flex items-center border border-carbon bg-paper-white transition-colors',
          'focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-carbon',
          disabled && 'bg-soft-mist opacity-70',
          error && 'border-ember',
          radiusClass,
        )}
      >
        <input
          id={inputId}
          disabled={disabled}
          aria-invalid={error ? true : undefined}
          aria-describedby={messageId}
          className={cn(
            'w-full bg-transparent px-4 py-2.5 text-sm font-medium text-carbon outline-none',
            'placeholder:text-carbon/45 disabled:cursor-not-allowed',
            inputClassName,
          )}
          {...rest}
        />
        {suffix ? (
          <span className="pr-4 text-xs font-bold tracking-wider text-carbon/70 select-none">
            {suffix}
          </span>
        ) : null}
      </div>

      {error ? (
        <p id={messageId} role="alert" className="text-xs font-bold text-ember">
          {error}
        </p>
      ) : hint ? (
        <p id={messageId} className="text-xs font-medium text-carbon/70">
          {hint}
        </p>
      ) : null}
    </div>
  )
}
