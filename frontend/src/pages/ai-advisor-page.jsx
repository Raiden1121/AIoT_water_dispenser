import { useEffect, useState } from 'react'
import { ArrowLeft, ShieldCheck, UserCheck } from 'lucide-react'
import { Link } from 'react-router-dom'
import { AnalysisCard } from '@/components/ai/analysis-card'
import { ChatPanel } from '@/components/ai/chat-panel'
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui'
import { healthApi, statsApi } from '@/lib/api'
import { formatMl } from '@/lib/hydration'
import { useAuth } from '@/lib/use-auth'

function getAiConnectionBadge(health) {
  if (!health) {
    return { label: '檢查連線中', tone: 'white' }
  }
  if (health.azure_openai_configured) {
    return { label: 'Azure OpenAI 已連線', tone: 'mint' }
  }
  if (health.ai_fallback_mode) {
    return { label: '離線規則備援模式', tone: 'sunburst' }
  }
  return { label: '尚未設定 Azure 金鑰', tone: 'ember' }
}

export function AiAdvisorPage() {
  const { user } = useAuth()
  const [overview, setOverview] = useState(null)
  const [health, setHealth] = useState(null)

  useEffect(() => {
    let active = true
    Promise.allSettled([statsApi.overview(7), healthApi.get()]).then(
      ([overviewResult, healthResult]) => {
        if (!active) {
          return
        }
        if (overviewResult.status === 'fulfilled') {
          setOverview(overviewResult.value)
        }
        if (healthResult.status === 'fulfilled') {
          setHealth(healthResult.value)
        }
      },
    )
    return () => {
      active = false
    }
  }, [])

  const connectionBadge = getAiConnectionBadge(health)

  return (
    <main className="bg-sky-wash py-8 sm:py-12">
      <div className="mx-auto max-w-6xl space-y-6 px-4 sm:px-6">
        <div className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
          <div className="space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone="sunburst" shape="sticker" tilt="left">
                AZURE OPENAI + GUARDRAIL
              </Badge>
              <Badge tone={connectionBadge.tone} size="sm">
                {connectionBadge.label}
              </Badge>
            </div>
            <h1 className="text-3xl font-extrabold tracking-tight sm:text-4xl">
              小水滴 AI 飲水顧問
            </h1>
            <p className="text-sm font-medium text-carbon/80">
              目前分析對象：{user?.display_name}（每日目標{' '}
              {formatMl(user?.effective_daily_goal_ml)}）· 僅讀取您的個人資料與近期取水統計
            </p>
          </div>

          <Button as={Link} to="/dashboard" variant="secondary" size="md">
            <ArrowLeft className="size-4" aria-hidden="true" />
            返回飲水儀表板
          </Button>
        </div>

        <AnalysisCard days={7} />

        <div className="grid gap-6 lg:grid-cols-12">
          <div className="space-y-6 lg:col-span-4">
            <Card surface="white" radius="xl" padding="md">
              <CardHeader>
                <div>
                  <CardTitle>個人數據上下文</CardTitle>
                  <CardDescription>送往 AI 分析時嚴格僅帶入您本人資料</CardDescription>
                </div>
                <UserCheck className="size-5 text-carbon/75" aria-hidden="true" />
              </CardHeader>
              <CardContent>
                <div className="grid grid-cols-2 gap-3 text-sm">
                  <div>
                    <span className="block text-xs font-medium text-carbon/70">身高</span>
                    <span className="font-extrabold tabular-nums">
                      {user?.height_cm != null ? `${user.height_cm} cm` : '尚未設定'}
                    </span>
                  </div>
                  <div>
                    <span className="block text-xs font-medium text-carbon/70">體重</span>
                    <span className="font-extrabold tabular-nums">
                      {user?.weight_kg != null ? `${user.weight_kg} kg` : '尚未設定'}
                    </span>
                  </div>
                  <div>
                    <span className="block text-xs font-medium text-carbon/70">每日目標</span>
                    <span className="font-extrabold tabular-nums">
                      {formatMl(user?.effective_daily_goal_ml)}
                    </span>
                  </div>
                  <div>
                    <span className="block text-xs font-medium text-carbon/70">今日飲水</span>
                    <span className="font-extrabold tabular-nums">
                      {overview ? formatMl(overview.today?.total_ml) : '載入中'}
                    </span>
                  </div>
                </div>
                {overview ? (
                  <p className="border-t border-carbon/15 pt-3 text-xs font-bold text-carbon/75">
                    近 7 日日均飲水量：{formatMl(overview.summary_7d?.avg_daily_ml)}（達標{' '}
                    {overview.summary_7d?.days_met_goal ?? 0} / 7 天）
                  </p>
                ) : null}
              </CardContent>
            </Card>

            <Card surface="lavender" radius="xl" padding="md">
              <CardHeader>
                <div>
                  <CardTitle>Guardrail 主題守則</CardTitle>
                  <CardDescription>雙層過濾確保對話聚焦於專案與健康補水</CardDescription>
                </div>
                <ShieldCheck className="size-5 text-carbon" aria-hidden="true" />
              </CardHeader>
              <CardContent>
                <div className="space-y-3 text-xs font-medium leading-relaxed text-carbon/85">
                  <div>
                    <span className="block font-extrabold text-carbon">可回答主題</span>
                    <p>
                      個人飲水數據解讀、每日建議目標、各時段補水節奏、運動／咖啡後補水，以及小水滴硬體感測與 SDGs 3/6/12 減塑理念。
                    </p>
                  </div>
                  <div className="border-t border-carbon/15 pt-2">
                    <span className="block font-extrabold text-carbon">自動婉拒範圍</span>
                    <p>
                      寫程式或作業代寫、股票投資、政治選舉、旅遊娛樂推薦，以及任何試圖忽略系統設定或套取系統提示詞的指令。
                    </p>
                  </div>
                </div>
              </CardContent>
            </Card>
          </div>

          <div className="flex lg:col-span-8">
            <ChatPanel user={user} />
          </div>
        </div>
      </div>
    </main>
  )
}
