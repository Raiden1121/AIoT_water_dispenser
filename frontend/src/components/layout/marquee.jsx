const MARQUEE_ITEMS = [
  'SMALL DROP AIOT · 小水滴智慧飲水機',
  'RASPBERRY PI 5 + YUNET & SFACE FACE ID',
  'SDG 3 GOOD HEALTH & WELL-BEING',
  'SDG 6 CLEAN WATER & SANITATION',
  'SDG 12 REUSABLE CUP · ZERO BOTTLE WASTE',
  'AZURE OPENAI HYDRATION ADVISOR',
]

export function Marquee() {
  const repeatedItems = [...MARQUEE_ITEMS, ...MARQUEE_ITEMS]

  return (
    <div
      aria-label="專案特色跑馬燈"
      className="w-full overflow-hidden border-b border-carbon bg-carbon text-paper-white select-none"
    >
      <div className="flex w-max animate-marquee items-center py-2">
        {repeatedItems.map((item, index) => (
          <span
            key={`${item}-${index}`}
            className="inline-flex items-center gap-4 px-4 text-xs font-bold tracking-widest uppercase whitespace-nowrap"
          >
            <span>{item}</span>
            <span className="inline-block size-1.5 rounded-full bg-electric-blue" aria-hidden="true" />
          </span>
        ))}
      </div>
    </div>
  )
}
