import { cn } from '@/lib/cn'

const TONE_CLASSES = {
  blue: 'bg-electric-blue text-carbon',
  mint: 'bg-mint-pop text-carbon',
  lavender: 'bg-lavender text-carbon',
  ember: 'bg-ember text-paper-white',
  sunburst: 'bg-sunburst text-carbon',
  violet: 'bg-voltage-violet text-paper-white',
  carbon: 'bg-carbon text-paper-white',
  white: 'bg-paper-white text-carbon',
  mist: 'bg-soft-mist text-carbon',
}

const SHAPE_CLASSES = {
  pill: 'rounded-full',
  sticker: 'rounded-sticker',
}

const TILT_CLASSES = {
  none: '',
  left: '-rotate-3',
  right: 'rotate-3',
}

const SIZE_CLASSES = {
  sm: 'px-2.5 py-0.5 text-xs gap-1',
  md: 'px-3.5 py-1 text-xs gap-1.5',
  lg: 'px-4 py-1.5 text-sm gap-2',
}

export function Badge({
  tone = 'white',
  shape = 'pill',
  tilt = 'none',
  size = 'md',
  className,
  children,
  ...rest
}) {
  const toneClass = TONE_CLASSES[tone] ?? TONE_CLASSES.white
  const shapeClass = SHAPE_CLASSES[shape] ?? SHAPE_CLASSES.pill
  const tiltClass = TILT_CLASSES[tilt] ?? TILT_CLASSES.none
  const sizeClass = SIZE_CLASSES[size] ?? SIZE_CLASSES.md

  return (
    <span
      className={cn(
        'inline-flex items-center justify-center border border-carbon font-bold tracking-wider whitespace-nowrap',
        toneClass,
        shapeClass,
        tiltClass,
        sizeClass,
        className,
      )}
      {...rest}
    >
      {children}
    </span>
  )
}
