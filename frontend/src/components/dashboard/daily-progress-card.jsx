import { CheckCircle2, Droplets } from 'lucide-react'
import { Cell, Pie, PieChart } from 'recharts'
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

export function DailyProgressCard({ today, summary7d, windowDays }) {
  const goalMl = Math.max(1, today?.goal_ml ?? 2000)
  const totalMl = Math.max(0, today?.total_ml ?? 0)
  const filledMl = Math.min(totalMl, goalMl)
  const remainingSlice = Math.max(0, goalMl - filledMl)

  const ringData = [
    { name: '已喝水量', value: filledMl },
    { name: '未達目標', value: remainingSlice > 0 ? remainingSlice : filledMl === 0 ? 1 : 0 },
  ]

  const progressColor = today?.goal_reached
    ? CHART_COLORS.mintPop
    : CHART_COLORS.electricBlue

  const avgPerCup = summary7d?.avg_per_dispense_ml ?? 0
  const cupUnit = avgPerCup >= 150 ? avgPerCup : 250
  const remainingMl = today?.remaining_ml ?? 0
  const cupsLeft = Math.max(1, Math.ceil(remainingMl / cupUnit))

  return (
    <Card surface="white" radius="xl" padding="md" className="flex size-full flex-col justify-between">
      <div>
        <CardHeader>
          <div>
            <CardTitle size="lg">今日飲水達成率</CardTitle>
            <CardDescription>台北時間（Asia/Taipei）即時累計</CardDescription>
          </div>
          <Badge tone={today?.goal_reached ? 'mint' : 'blue'} size="sm">
            {today?.date ?? '今日'}
          </Badge>
        </CardHeader>

        <CardContent>
          <div className="grid items-center gap-6 sm:grid-cols-2">
            <div className="relative mx-auto flex size-48 items-center justify-center">
              <PieChart width={192} height={192}>
                <Pie
                  data={ringData}
                  dataKey="value"
                  cx="50%"
                  cy="50%"
                  innerRadius={58}
                  outerRadius={84}
                  startAngle={90}
                  endAngle={-270}
                  stroke={CHART_COLORS.carbon}
                  strokeWidth={1.5}
                  isAnimationActive={false}
                >
                  <Cell fill={filledMl > 0 ? progressColor : CHART_COLORS.softMist} />
                  <Cell fill={CHART_COLORS.softMist} />
                </Pie>
              </PieChart>

              <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center">
                <span className="text-3xl font-extrabold tabular-nums text-carbon">
                  {today?.completion_pct ?? 0}%
                </span>
                <span className="text-xs font-bold text-carbon/70">今日達成</span>
              </div>
            </div>

            <div className="space-y-4">
              <div>
                <p className="text-xs font-bold text-carbon/70">今日總取水量 / 目標</p>
                <p className="mt-1 text-3xl font-extrabold tabular-nums text-carbon">
                  {formatMl(totalMl)}
                </p>
                <p className="text-sm font-bold tabular-nums text-carbon/70">
                  目標 {formatMl(goalMl)}
                </p>
              </div>

              <div className="flex flex-wrap gap-2">
                <Badge tone="white" size="sm">
                  <Droplets className="size-3.5" aria-hidden="true" />
                  今日取水 {today?.count ?? 0} 次
                </Badge>
                <Badge tone={today?.goal_reached ? 'mint' : 'sunburst'} size="sm">
                  {today?.goal_reached ? (
                    <>
                      <CheckCircle2 className="size-3.5" aria-hidden="true" />
                      已達標！
                    </>
                  ) : (
                    `還差 ${formatMl(today?.remaining_ml ?? goalMl)}`
                  )}
                </Badge>
              </div>

              <div className="grid grid-cols-2 gap-2 border-t border-carbon/15 pt-3 text-xs">
                <div>
                  <span className="block font-medium text-carbon/70">
                    近 {windowDays} 日均飲
                  </span>
                  <span className="font-extrabold tabular-nums">
                    {formatMl(summary7d?.avg_daily_ml ?? 0)}
                  </span>
                </div>
                <div>
                  <span className="block font-medium text-carbon/70">達標天數</span>
                  <span className="font-extrabold tabular-nums">
                    {summary7d?.days_met_goal ?? 0} / {windowDays} 天
                  </span>
                </div>
              </div>
            </div>
          </div>
        </CardContent>
      </div>

      <Card surface="sky" radius="md" padding="sm" className="mt-5">
        {(today?.count ?? 0) === 0 ? (
          <p className="text-xs font-bold text-carbon/85">
            今日尚無取水紀錄，快拿環保杯去小水滴喝第一杯水吧！
          </p>
        ) : today?.goal_reached ? (
          <p className="text-xs font-bold text-carbon/85">
            今日飲水目標已達成！平均單次取水 {avgPerCup > 0 ? formatMl(avgPerCup) : '250 mL'}，繼續保持均勻補水節奏。
          </p>
        ) : (
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-xs font-bold text-carbon/85">
              平均單次取水 {avgPerCup > 0 ? formatMl(avgPerCup) : '約 250 mL'}（依近 {windowDays} 日紀錄）
            </p>
            <Badge tone="white" size="sm">
              估計再喝 {cupsLeft} 杯達標
            </Badge>
          </div>
        )}
      </Card>
    </Card>
  )
}
