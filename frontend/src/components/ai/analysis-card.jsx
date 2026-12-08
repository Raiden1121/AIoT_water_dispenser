import { useState } from 'react'
import { Bot, RefreshCw, Sparkles } from 'lucide-react'
import { Link } from 'react-router-dom'
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui'
import { ApiError, aiApi } from '@/lib/api'

const STATUS_BADGE_MAP = {
  excellent: { label: '補水表現極佳', tone: 'mint' },
  on_track: { label: '節奏穩定進行中', tone: 'blue' },
  needs_attention: { label: '建議加強補水', tone: 'sunburst' },
  no_data: { label: '尚未累積紀錄', tone: 'mist' },
}

function formatGeneratedTime(isoString) {
  if (!isoString) {
    return ''
  }
  const date = new Date(isoString)
  if (Number.isNaN(date.getTime())) {
    return ''
  }
  return date.toLocaleString('zh-TW', {
    hour12: false,
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export function AnalysisCard({ days = 7, showAdvisorLink = false }) {
  const [result, setResult] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)

  async function handleAnalyze() {
    setLoading(true)
    setError(null)
    try {
      const data = await aiApi.analyze(days)
      setResult(data)
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : '無法產出個人飲水 AI 分析，請稍後再試',
      )
    } finally {
      setLoading(false)
    }
  }

  const analysis = result?.analysis
  const statusMeta =
    STATUS_BADGE_MAP[analysis?.hydration_status] ?? STATUS_BADGE_MAP.on_track
  const generatedLabel = formatGeneratedTime(result?.generated_at)

  return (
    <Card surface="white" radius="xl" padding="md">
      <CardHeader className="flex-wrap">
        <div>
          <CardTitle size="lg">AI 個人飲水分析（MVP）</CardTitle>
          <CardDescription>
            自動結合您的身高、體重、每日目標與近 {days} 天飲水數據產出建議
          </CardDescription>
        </div>

        <div className="flex flex-wrap gap-2">
          <Button
            variant="primary"
            size="sm"
            disabled={loading}
            onClick={handleAnalyze}
          >
            {loading ? (
              <RefreshCw className="size-4 animate-spin" aria-hidden="true" />
            ) : (
              <Sparkles className="size-4" aria-hidden="true" />
            )}
            {loading ? '分析中...' : result ? '重新分析' : '產生 AI 分析'}
          </Button>
          {showAdvisorLink ? (
            <Button as={Link} to="/ai" variant="violet" size="sm">
              <Bot className="size-4" aria-hidden="true" />
              開啟 AI 顧問聊天
            </Button>
          ) : null}
        </div>
      </CardHeader>

      <CardContent>
        {error ? (
          <Card surface="lavender" radius="md" padding="sm">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <p role="alert" className="text-sm font-bold text-ember">
                {error}
              </p>
              <Button
                variant="secondary"
                size="sm"
                disabled={loading}
                onClick={handleAnalyze}
              >
                重試分析
              </Button>
            </div>
          </Card>
        ) : null}

        {loading ? (
          <Card surface="sky" radius="md" padding="sm">
            <p role="status" className="text-sm font-bold text-carbon">
              正在透過 Azure OpenAI 分析您的近期飲水數據...
            </p>
          </Card>
        ) : null}

        {!loading && !error && !analysis ? (
          <Card surface="sky" radius="md" padding="sm">
            <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
              <div className="space-y-1">
                <p className="text-sm font-extrabold text-carbon">
                  點擊按鈕立即彙整您的個人補水報告
                </p>
                <p className="text-xs font-medium text-carbon/80">
                  分析內容涵蓋：身體數值與每日建議目標、近 {days} 天四時段喝水習慣、以及 3 條個人化補水行動建議。
                </p>
              </div>
              <Button
                variant="primary"
                size="md"
                className="shrink-0"
                onClick={handleAnalyze}
              >
                <Sparkles className="size-4" aria-hidden="true" />
                產生個人飲水分析
              </Button>
            </div>
          </Card>
        ) : null}

        {!loading && analysis ? (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone={statusMeta.tone} size="sm">
                {statusMeta.label}
              </Badge>
              {result?.source === 'fallback_rule' ? (
                <Badge tone="sunburst" size="sm">
                  離線規則摘要
                </Badge>
              ) : (
                <Badge tone="lavender" size="sm">
                  Azure OpenAI · {result?.model}
                </Badge>
              )}
            </div>

            {result?.fallback_notice ? (
              <Card surface="sunburst" radius="md" padding="sm">
                <p role="status" className="text-xs font-bold text-carbon">
                  {result.fallback_notice}
                </p>
              </Card>
            ) : null}

            <Card surface="sky" radius="md" padding="sm">
              <div className="space-y-2">
                <p className="text-base font-extrabold text-carbon">
                  {analysis.headline}
                </p>
                <p className="text-sm font-medium leading-relaxed text-carbon/90">
                  {analysis.summary}
                </p>
                <p className="border-t border-carbon/15 pt-2 text-xs font-bold text-carbon/80">
                  {analysis.goal_explanation}
                </p>
              </div>
            </Card>

            <div className="grid gap-3 md:grid-cols-3">
              {analysis.tips.map((tip, idx) => (
                <Card key={tip.title} surface="white" radius="md" padding="sm">
                  <div className="space-y-2">
                    <Badge tone="mint" size="sm">
                      建議 0{idx + 1}
                    </Badge>
                    <p className="text-sm font-extrabold text-carbon">{tip.title}</p>
                    <p className="text-xs font-medium leading-relaxed text-carbon/80">
                      {tip.detail}
                    </p>
                  </div>
                </Card>
              ))}
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 text-xs font-medium text-carbon/70">
              <span>
                {generatedLabel ? `產生時間：${generatedLabel}` : null}
              </span>
              <span>※ 以上分析僅供日常健康補水參考，非醫療診斷。</span>
            </div>
          </div>
        ) : null}
      </CardContent>
    </Card>
  )
}
