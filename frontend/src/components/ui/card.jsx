import { cn } from '@/lib/cn'

const SURFACE_CLASSES = {
  white: 'bg-paper-white text-carbon',
  sky: 'bg-sky-wash text-carbon',
  lavender: 'bg-lavender text-carbon',
  violet: 'bg-voltage-violet text-paper-white',
  mint: 'bg-mint-pop text-carbon',
  sunburst: 'bg-sunburst text-carbon',
  ember: 'bg-ember text-paper-white',
  gray: 'bg-concrete-gray text-carbon',
  mist: 'bg-soft-mist text-carbon',
}

const RADIUS_CLASSES = {
  md: 'rounded-card',
  lg: 'rounded-card-lg',
  xl: 'rounded-card-xl',
}

const PADDING_CLASSES = {
  none: 'p-0',
  sm: 'p-4',
  md: 'p-6',
  lg: 'p-8',
}

export function Card({
  as: Component = 'div',
  surface = 'white',
  radius = 'md',
  padding = 'md',
  className,
  children,
  ...rest
}) {
  const surfaceClass = SURFACE_CLASSES[surface] ?? SURFACE_CLASSES.white
  const radiusClass = RADIUS_CLASSES[radius] ?? RADIUS_CLASSES.md
  const paddingClass = PADDING_CLASSES[padding] ?? PADDING_CLASSES.md

  return (
    <Component
      className={cn(
        'border border-carbon',
        surfaceClass,
        radiusClass,
        paddingClass,
        className,
      )}
      {...rest}
    >
      {children}
    </Component>
  )
}

export function CardHeader({ className, children, ...rest }) {
  return (
    <div
      className={cn('flex items-start justify-between gap-3 mb-4', className)}
      {...rest}
    >
      {children}
    </div>
  )
}

const TITLE_SIZE_CLASSES = {
  md: 'text-xl',
  lg: 'text-2xl',
}

export function CardTitle({
  as: Component = 'h3',
  size = 'md',
  className,
  children,
  ...rest
}) {
  const sizeClass = TITLE_SIZE_CLASSES[size] ?? TITLE_SIZE_CLASSES.md

  return (
    <Component
      className={cn(
        'font-bold leading-snug tracking-tight',
        sizeClass,
        className,
      )}
      {...rest}
    >
      {children}
    </Component>
  )
}

export function CardDescription({ className, children, ...rest }) {
  return (
    <p className={cn('text-sm font-medium leading-relaxed opacity-85', className)} {...rest}>
      {children}
    </p>
  )
}

export function CardContent({ className, children, ...rest }) {
  return (
    <div className={cn('space-y-4', className)} {...rest}>
      {children}
    </div>
  )
}

export function CardFooter({ divider = false, className, children, ...rest }) {
  return (
    <div
      className={cn(
        'mt-6 flex flex-wrap items-center justify-between gap-3',
        divider && 'border-t border-carbon/20 pt-4',
        className,
      )}
      {...rest}
    >
      {children}
    </div>
  )
}
