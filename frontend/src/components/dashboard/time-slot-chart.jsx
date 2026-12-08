import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import {
  Badge,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui'
import {
  CHART_COLORS,
  TIME_SLOT_BADGE_TONES,
  TIME_SLOT_COLORS,
} from '@/lib/chart-tokens'
import { formatMl } from '@/lib/hydration'

function TimeSlotTooltip({ active, payload }) {
  if (!active || !payload?.length) {
    return null
  }
  const slot = payload[0].payload
  return (
    <div className="rounded-card border border-carbon bg-paper-white p-3 text-xs font-bold text-carbon">
      <p className="text-sm font-extrabold">
        {slot.label}（{slot.range}）
      </p>
      <p className="mt-1 tabular-nums">總水量：{formatMl(slot.total_ml)}</p>
      <p className="tabular-nums">
        佔比：{slot.share_pct}%（{slot.count} 次）
      </p>
    </div>
  )
}

export function TimeSlotChart({ timeSlots = [], dominantSlot = null, totalCount = 0 }) {
  return (
    <Card surface="white" radius="xl" padding="md">
      <CardHeader>
        <div>
          <CardTitle size="lg">一日四時段補水分佈</CardTitle>
          <CardDescription>
            統計晨間、午後、傍晚與夜間補水比例，找出集中或偏少飲水時段
          </CardDescription>
        </div>
        <Badge tone="lavender" size="sm">
          近 7 天佔比
        </Badge>
      </CardHeader>

      <CardContent>
        {totalCount === 0 ? (
          <Card surface="sky" radius="md" padding="lg">
            <p className="text-center text-sm font-bold text-carbon/80">
              尚無時段分佈資料，累積取水後將自動分析您的早／午／晚／夜喝水節奏。
            </p>
          </Card>
        ) : (
          <>
            <div className="h-52 w-full">
              <ResponsiveContainer
                width="100%"
                height="100%"
                minWidth={240}
                minHeight={180}
                initialDimension={{ width: 480, height: 200 }}
              >
                <BarChart
                  data={timeSlots}
                  layout="vertical"
                  margin={{ top: 6, right: 16, left: 0, bottom: 6 }}
                >
                  <CartesianGrid
                    strokeDasharray="3 3"
                    horizontal={false}
                    stroke={CHART_COLORS.softMist}
                  />
                  <XAxis
                    type="number"
                    stroke={CHART_COLORS.carbon}
                    tick={{ fontSize: 12, fontWeight: 700, fill: CHART_COLORS.carbon }}
                    tickLine={false}
                  />
                  <YAxis
                    type="category"
                    dataKey="label"
                    width={52}
                    stroke={CHART_COLORS.carbon}
                    tick={{ fontSize: 13, fontWeight: 700, fill: CHART_COLORS.carbon }}
                    tickLine={false}
                  />
                  <Tooltip content={<TimeSlotTooltip />} />
                  <Bar
                    dataKey="total_ml"
                    stroke={CHART_COLORS.carbon}
                    strokeWidth={1.5}
                    radius={[0, 8, 8, 0]}
                    isAnimationActive={false}
                  >
                    {timeSlots.map((slot) => (
                      <Cell
                        key={slot.key}
                        fill={TIME_SLOT_COLORS[slot.key] ?? CHART_COLORS.electricBlue}
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>

            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              {timeSlots.map((slot) => {
                const isDominant = slot.key === dominantSlot && slot.total_ml > 0
                return (
                  <Card
                    key={slot.key}
                    surface={isDominant ? 'sky' : 'white'}
                    radius="md"
                    padding="sm"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-1.5">
                      <Badge tone={TIME_SLOT_BADGE_TONES[slot.key] ?? 'white'} size="sm">
                        {slot.label}
                      </Badge>
                      {isDominant ? (
                        <Badge tone="carbon" size="sm">
                          最常補水
                        </Badge>
                      ) : null}
                    </div>
                    <p className="mt-2 text-xl font-extrabold tabular-nums">
                      {slot.share_pct}%
                    </p>
                    <p className="text-xs font-bold tabular-nums text-carbon/80">
                      {formatMl(slot.total_ml)} · {slot.count} 次
                    </p>
                    <p className="mt-0.5 text-xs font-medium text-carbon/65">
                      {slot.range}
                    </p>
                  </Card>
                )
              })}
            </div>
          </>
        )}
      </CardContent>
    </Card>
  )
}
