import { cn } from '@/lib/cn'

/**
 * Unified brand mark matching the physical Raspberry Pi 2.8" LCD standby logo:
 * a clean water droplet enclosing a heartbeat pulse waveform and health cross.
 */
export function WaterDropLogo({ className, size = 'md' }) {
  const sizeClass =
    size === 'lg' ? 'size-14' : size === 'sm' ? 'size-8' : 'size-10'

  return (
    <span
      className={cn(
        'inline-flex shrink-0 items-center justify-center rounded-full border border-carbon bg-paper-white',
        sizeClass,
        className,
      )}
    >
      <svg
        viewBox="0 0 64 64"
        className="size-4/5"
        aria-hidden="true"
        fill="none"
      >
        <path
          d="M32 7C27 15 16 27 14 38C12.5 47.5 20 55 32 55C44 55 51.5 47.5 50 38C48 27 37 15 32 7Z"
          className="fill-sky-wash stroke-carbon"
          strokeWidth="3"
          strokeLinejoin="round"
        />
        <path
          d="M21 38H25.5L28 33.5L30.5 41L33 28.5L36 43.5L39 35.5L41 38H44.5"
          className="stroke-electric-blue"
          strokeWidth="3"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <path
          d="M21 38H24.5M41.5 38H44.5"
          className="stroke-carbon"
          strokeWidth="3"
          strokeLinecap="round"
        />
        <path
          d="M41 24V30M38 27H44"
          className="stroke-carbon"
          strokeWidth="2.6"
          strokeLinecap="round"
        />
      </svg>
    </span>
  )
}
