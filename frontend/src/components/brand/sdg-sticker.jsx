import sdg03Img from '@/assets/sdgs/sdg-03-health.png'
import sdg06Img from '@/assets/sdgs/sdg-06-clean-water.png'
import sdg12Img from '@/assets/sdgs/sdg-12-responsible-consumption.png'
import sdgWheelImg from '@/assets/sdgs/sdg-wheel.png'
import { cn } from '@/lib/cn'

const SDG_MEDIA = {
  3: {
    src: sdg03Img,
    alt: 'SDG 3 Good Health and Well-Being 官方圖示',
  },
  6: {
    src: sdg06Img,
    alt: 'SDG 6 Clean Water and Sanitation 官方圖示',
  },
  12: {
    src: sdg12Img,
    alt: 'SDG 12 Responsible Consumption and Production 官方圖示',
  },
  wheel: {
    src: sdgWheelImg,
    alt: 'UN SDGs 永續發展目標彩環圖示',
  },
}

const SIZE_CLASSES = {
  sm: 'size-14 p-1',
  md: 'size-24 p-1.5',
  lg: 'size-28 p-2',
}

const TILT_CLASSES = {
  none: '',
  left: '-rotate-3',
  right: 'rotate-3',
}

/**
 * Hand-cut sticker wrapper around the official UN SDG tile icons.
 */
export function SdgIconSticker({
  goal,
  size = 'md',
  tilt = 'none',
  className,
}) {
  const media = SDG_MEDIA[goal] ?? SDG_MEDIA.wheel
  const sizeClass = SIZE_CLASSES[size] ?? SIZE_CLASSES.md
  const tiltClass = TILT_CLASSES[tilt] ?? TILT_CLASSES.none

  return (
    <div
      className={cn(
        'inline-flex shrink-0 items-center justify-center rounded-card border border-carbon bg-paper-white',
        sizeClass,
        tiltClass,
        className,
      )}
    >
      <img
        src={media.src}
        alt={media.alt}
        className="size-full rounded-xl border border-carbon/15 object-cover"
      />
    </div>
  )
}
