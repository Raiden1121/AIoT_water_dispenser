import { ChevronLeft, ChevronRight, Droplets } from 'lucide-react'
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from '@/components/ui'
import { cn } from '@/lib/cn'
import {
  formatDuration,
  formatMl,
  formatTaipeiDateTime,
  getStopReasonMeta,
} from '@/lib/hydration'

function MeasurementBadge({ status }) {
  const label = status === 'estimated' ? '估計' : status === 'confirmed' ? '已校正' : '未標記'
  const tone = status === 'estimated' ? 'sunburst' : status === 'confirmed' ? 'mint' : 'mist'
  return <Badge tone={tone} size="sm">{label}</Badge>
}

export function RecordsTable({
  items = [],
  total = 0,
  limit = 8,
  offset = 0,
  hasMore = false,
  loading = false,
  onPageChange,
}) {
  const currentPage = Math.floor(offset / limit) + 1
  const totalPages = Math.max(1, Math.ceil(total / limit))

  return (
    <Card surface="white" radius="xl" padding="md">
      <CardHeader>
        <div>
          <CardTitle size="lg">近期取水明細</CardTitle>
          <CardDescription>
            依取水開始時間由新到舊排列，顯示每次出水量、耗時與感測停止原因
          </CardDescription>
        </div>
        <Badge tone="blue" size="sm">
          共 {total} 筆
        </Badge>
      </CardHeader>

      <CardContent>
        {!loading && items.length === 0 ? (
          <Card surface="sky" radius="md" padding="lg">
            <div className="flex flex-col items-center gap-2 text-center">
              <Droplets className="size-6 text-carbon/75" aria-hidden="true" />
              <p className="text-sm font-bold text-carbon/85">
                目前尚無取水明細。於小水滴飲水機完成臉部辨識並取水後，紀錄會即時顯示於此。
              </p>
            </div>
          </Card>
        ) : (
          <>
            {/* Desktop Table */}
            <div className="hidden overflow-hidden rounded-card border border-carbon md:block">
              <table className="w-full border-collapse text-left text-sm">
                <thead className="border-b border-carbon bg-sky-wash text-xs font-extrabold uppercase">
                  <tr>
                    <th className="px-4 py-3">取水時間（台北）</th>
                    <th className="px-4 py-3">取水量</th>
                    <th className="px-4 py-3">出水耗時</th>
                    <th className="px-4 py-3">停止原因</th>
                    <th className="px-4 py-3 text-right">脈波數</th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((row, idx) => {
                    const reason = getStopReasonMeta(row.stop_reason)
                    const rowTone = idx % 2 === 1 ? 'bg-soft-mist/40' : 'bg-paper-white'
                    return (
                      <tr
                        key={row.id ?? row.session_id}
                        className={cn('border-b border-carbon/15 last:border-b-0', rowTone)}
                      >
                        <td className="px-4 py-3 font-bold tabular-nums">
                          {formatTaipeiDateTime(row.started_at)}
                        </td>
                        <td className="px-4 py-3 font-extrabold tabular-nums">
                          <span className="inline-flex items-center gap-2">
                            {formatMl(row.volume_ml)}
                            <MeasurementBadge status={row.measurement_status} />
                          </span>
                        </td>
                        <td className="px-4 py-3 font-medium tabular-nums">
                          {formatDuration(row.duration_seconds)}
                        </td>
                        <td className="px-4 py-3">
                          <Badge tone={reason.tone} size="sm">
                            {reason.label}
                          </Badge>
                        </td>
                        <td className="px-4 py-3 text-right font-medium tabular-nums text-carbon/75">
                          {row.pulses ?? 0}
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>

            {/* Mobile Card List (390px friendly, zero horizontal overflow) */}
            <div className="space-y-3 md:hidden">
              {items.map((row) => {
                const reason = getStopReasonMeta(row.stop_reason)
                return (
                  <Card
                    key={row.id ?? row.session_id}
                    surface="white"
                    radius="md"
                    padding="sm"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <p className="text-lg font-extrabold tabular-nums">
                          {formatMl(row.volume_ml)}
                        </p>
                        <MeasurementBadge status={row.measurement_status} />
                        <p className="text-xs font-bold tabular-nums text-carbon/75">
                          {formatTaipeiDateTime(row.started_at)}
                        </p>
                      </div>
                      <Badge tone={reason.tone} size="sm">
                        {reason.label}
                      </Badge>
                    </div>
                    <div className="mt-2 flex items-center justify-between text-xs font-medium text-carbon/75">
                      <span>耗時：{formatDuration(row.duration_seconds)}</span>
                      <span className="tabular-nums">脈波：{row.pulses ?? 0}</span>
                    </div>
                  </Card>
                )
              })}
            </div>
          </>
        )}
      </CardContent>

      <CardFooter divider>
        <p className="text-xs font-medium text-carbon/70">
          註：數據來自飲水機水流量計（YF-S401），單位為 mL；「估計」表示仍使用暫定校正係數。
        </p>

        {total > limit ? (
          <div className="flex items-center gap-2">
            <span className="text-xs font-bold tabular-nums">
              第 {currentPage} / {totalPages} 頁
            </span>
            <Button
              variant="secondary"
              size="sm"
              disabled={offset === 0 || loading}
              onClick={() => onPageChange?.(Math.max(0, offset - limit))}
            >
              <ChevronLeft className="size-3.5" aria-hidden="true" />
              上一頁
            </Button>
            <Button
              variant="secondary"
              size="sm"
              disabled={!hasMore || loading}
              onClick={() => onPageChange?.(offset + limit)}
            >
              下一頁
              <ChevronRight className="size-3.5" aria-hidden="true" />
            </Button>
          </div>
        ) : null}
      </CardFooter>
    </Card>
  )
}
