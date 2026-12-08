import { cn } from '@/lib/cn'

const VARIANT_CLASSES = {
  primary:
    'bg-carbon text-paper-white border-carbon hover:opacity-85 active:translate-y-px',
  secondary:
    'bg-paper-white text-carbon border-carbon hover:bg-soft-mist active:translate-y-px',
  ghost:
    'bg-soft-mist text-carbon border-carbon hover:bg-paper-white active:translate-y-px',
  nav:
    'bg-paper-white text-carbon border-carbon hover:bg-sky-wash active:translate-y-px',
  violet:
    'bg-voltage-violet text-paper-white border-carbon hover:opacity-90 active:translate-y-px',
}

const SIZE_CLASSES = {
  sm: 'px-3 py-1.5 text-xs gap-1.5',
  md: 'px-4 py-2.5 text-sm gap-2',
  lg: 'px-6 py-3.5 text-base gap-2',
  icon: 'size-10 p-0',
}

export function Button({
  as: Component = 'button',
  variant = 'primary',
  size = 'md',
  type = 'button',
  disabled = false,
  className,
  children,
  ...rest
}) {
  const variantClass = VARIANT_CLASSES[variant] ?? VARIANT_CLASSES.primary
  const sizeClass = SIZE_CLASSES[size] ?? SIZE_CLASSES.md
  const isNativeButton = Component === 'button'

  return (
    <Component
      {...(isNativeButton ? { type, disabled } : {})}
      aria-disabled={!isNativeButton && disabled ? true : undefined}
      className={cn(
        'inline-flex items-center justify-center rounded-full border font-bold tracking-wider transition-colors duration-150 select-none cursor-pointer',
        'focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-carbon',
        'disabled:bg-soft-mist disabled:text-carbon/50 disabled:cursor-not-allowed disabled:opacity-100',
        variantClass,
        sizeClass,
        className,
      )}
      {...rest}
    >
      {children}
    </Component>
  )
}
