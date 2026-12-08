import { cn } from '@/lib/cn'

function buildPeriodicWavePath({ startX, periods, period, peakY, troughY }) {
  const handle = Math.round(period * 0.18125)
  const half = period / 2
  const segments = [`M${startX} ${troughY}`]

  for (let i = 0; i < periods; i += 1) {
    const x0 = startX + i * period
    const midX = x0 + half
    const endX = x0 + period
    segments.push(
      `C${x0 + handle} ${troughY} ${midX - handle} ${peakY} ${midX} ${peakY}`,
      `C${midX + handle} ${peakY} ${endX - handle} ${troughY} ${endX} ${troughY}`,
    )
  }

  return segments.join(' ')
}

const HERO_RIBBON_PATH = buildPeriodicWavePath({
  startX: -800,
  periods: 5,
  period: 800,
  peakY: 104,
  troughY: 220,
})

const HERO_HIGHLIGHT_PATH = buildPeriodicWavePath({
  startX: -800,
  periods: 5,
  period: 800,
  peakY: 90,
  troughY: 206,
})

const BAND_RIBBON_PATH = buildPeriodicWavePath({
  startX: -800,
  periods: 5,
  period: 800,
  peakY: 52,
  troughY: 132,
})

const BAND_HIGHLIGHT_PATH = buildPeriodicWavePath({
  startX: -800,
  periods: 5,
  period: 800,
  peakY: 42,
  troughY: 122,
})

/**
 * Signature Slush motif: full-bleed inflated curved tubular Electric Blue ribbon
 * with crisp Carbon black outline and flat specular tube highlight (no gradients).
 * Seamless periodic wave shifts horizontally/vertically while scrolling via CSS vars.
 */
export function RibbonGraphic({ className, variant = 'hero' }) {
  if (variant === 'band') {
    return (
      <svg
        viewBox="0 10 1200 165"
        fill="none"
        aria-hidden="true"
        className={cn('block h-auto w-full pointer-events-none select-none', className)}
      >
        <g className="scroll-wave-ribbon">
          <path
            d={BAND_RIBBON_PATH}
            className="stroke-carbon"
            strokeWidth="54"
            strokeLinecap="round"
          />
          <path
            d={BAND_RIBBON_PATH}
            className="stroke-electric-blue"
            strokeWidth="48"
            strokeLinecap="round"
          />
          <path
            d={BAND_HIGHLIGHT_PATH}
            className="stroke-sky-wash"
            strokeWidth="10"
            strokeLinecap="round"
            strokeDasharray="36 22"
          />
        </g>
      </svg>
    )
  }

  return (
    <svg
      viewBox="0 45 1200 235"
      fill="none"
      aria-hidden="true"
      className={cn('block h-auto w-full pointer-events-none select-none', className)}
    >
      <g className="scroll-wave-ribbon">
        <path
          d={HERO_RIBBON_PATH}
          className="stroke-carbon"
          strokeWidth="74"
          strokeLinecap="round"
        />
        <path
          d={HERO_RIBBON_PATH}
          className="stroke-electric-blue"
          strokeWidth="68"
          strokeLinecap="round"
        />
        <path
          d={HERO_HIGHLIGHT_PATH}
          className="stroke-sky-wash"
          strokeWidth="12"
          strokeLinecap="round"
        />
      </g>
    </svg>
  )
}
