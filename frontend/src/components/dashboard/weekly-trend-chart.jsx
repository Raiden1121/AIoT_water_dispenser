import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ReferenceLine,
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
import { CHART_COLORS } from '@/lib/chart-tokens'
import { formatMl } from '@/lib/hydration'

function WeeklyTooltip({ active, payload }) {
  if (!active || !payload?.length) {
    return null
  }
  const day = payload[0].payload
  return (
    <div className="rounded-card border border-carbon bg-paper-white p-3 text-xs font-bold text-carbon">
      <p className="text-sm font-extrabold">
        {day.date}（週{day.weekday}）
      </p>
      <p className="mt-1 tabular-nums">取水量：{formatMl(day.total_ml)}</p>
      <p className="tabular-nums">取水次數：{day.count} 次</p>
      <p className="mt-0.5">狀態：{day.goal_reached ? '已達標' : '未達標'}</p>
    </div>
  )
}

export function WeeklyTrendChart({ weekly = [], goalMl = 2000, totalCount = 0 }) {
  const maxDayMl = weekly.reduce((acc, item) => Math.max(acc, item.total_ml ?? 0), 0)
  const yMax = Math.max(Math.ceil((Math.max(goalMl, maxDayMl) * 1.15) / 250) * 250, 500)

  return (
    <Card surface="white" radius="xl" padding="md" className="flex size-full flex-col justify-between">
      <CardHeader>
        <div>
          <CardTitle size="lg">近 7 天飲水趨勢</CardTitle>
          <CardDescription>每日取水總量與個人目標基準線比較</CardDescription>
        </div>
        <Badge tone="sunburst" size="sm">
          目標虛線 {formatMl(goalMl)}
        </Badge>
      </CardHeader>

      <CardContent>
        {totalCount === 0 ? (
          <Card surface="sky" radius="md" padding="lg">
            <p className="text-center text-sm font-bold text-carbon/80">
              尚無近 7 天取水數據，完成取水後將自動繪製每日趨勢柱狀圖。
            </p>
          </Card>
        ) : (
          <>
            <div className="h-64 w-full">
              <ResponsiveContainer
                width="100%"
                height="100%"
                minWidth={240}
                minHeight={200}
                initialDimension={{ width: 480, height: 240 }}
              >
                <BarChart data={weekly} margin={{ top: 12, right: 12, left: -12, bottom: 4 }}>
                  <CartesianGrid
                    strokeDasharray="3 3"
                    vertical={false}
                    stroke={CHART_COLORS.softMist}
                  />
                  <XAxis
                    dataKey="label"
                    stroke={CHART_COLORS.carbon}
                    tick={{ fontSize: 12, fontWeight: 700, fill: CHART_COLORS.carbon }}
                    tickLine={false}
                  />
                  <YAxis
                    domain={[0, yMax]}
                    stroke={CHART_COLORS.carbon}
                    tick={{ fontSize: 12, fontWeight: 700, fill: CHART_COLORS.carbon }}
                    tickLine={false}
                  />
                  <Tooltip content={<WeeklyTooltip />} />
                  <ReferenceLine
                    y={goalMl}
                    stroke={CHART_COLORS.carbon}
                    strokeWidth={2}
                    strokeDasharray="6 4"
                  />
                  <Bar
                    dataKey="total_ml"
                    stroke={CHART_COLORS.carbon}
                    strokeWidth={1.5}
                    radius={[8, 8, 0, 0]}
                    isAnimationActive={false}
                  >
                    {weekly.map((entry) => (
                      <Cell
                        key={entry.date}
                        fill={
                          entry.goal_reached
                            ? CHART_COLORS.mintPop
                            : CHART_COLORS.electricBlue
                        }
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>

            <div className="flex flex-wrap items-center gap-2 pt-1 text-xs font-bold">
              <Badge tone="mint" size="sm">
                已達標日
              </Badge>
              <Badge tone="blue" size="sm">
                未達標日
              </Badge>
              <Badge tone="white" size="sm">
                --- 每日建議目標
              </Badge>
            </div>
          </>
        )}
      </CardContent>
    </Card>
  )
}
