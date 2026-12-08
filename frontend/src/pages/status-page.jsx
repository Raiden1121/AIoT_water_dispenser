import { useCallback, useEffect, useState } from 'react'
import {
  Activity,
  CheckCircle2,
  Database,
  RefreshCw,
  ServerCrash,
  Sparkles,
  Wifi,
} from 'lucide-react'
import { Link } from 'react-router-dom'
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

export function StatusPage() {
  const [state, setState] = useState({
    status: 'checking',
    latencyMs: null,
    payload: null,
    errorMessage: null,
    checkedAt: null,
  })

  const fetchApiHealth = useCallback(async () => {
    const startedAt = performance.now()
    try {
      const response = await fetch('/api/health', {
        method: 'GET',
        headers: { Accept: 'application/json' },
      })
      const elapsedMs = Math.max(1, Math.round(performance.now() - startedAt))

      if (!response.ok) {
        throw new Error(`HTTP ${response.status}`)
      }

      const contentType = response.headers.get('content-type') ?? ''
      if (!contentType.includes('application/json')) {
        throw new Error('回應格式非 JSON（後端服務可能尚未啟動）')
      }

      const data = await response.json()
      return {
        status: data?.status === 'ok' ? 'online' : 'degraded',
        latencyMs: elapsedMs,
        payload: data,
        errorMessage: null,
        checkedAt: new Date().toLocaleTimeString('zh-TW', { hour12: false }),
      }
    } catch (error) {
      return {
        status: 'offline',
        latencyMs: null,
        payload: null,
        errorMessage:
          error instanceof Error ? error.message : '無法連線至後端 /api/health',
        checkedAt: new Date().toLocaleTimeString('zh-TW', { hour12: false }),
      }
    }
  }, [])

  useEffect(() => {
    let active = true
    fetchApiHealth().then((nextState) => {
      if (active) {
        setState(nextState)
      }
    })
    return () => {
      active = false
    }
  }, [fetchApiHealth])

  async function handleManualRecheck() {
    setState((prev) => ({
      ...prev,
      status: 'checking',
      errorMessage: null,
    }))
    const nextState = await fetchApiHealth()
    setState(nextState)
  }

  const isOnline = state.status === 'online'
  const isChecking = state.status === 'checking'

  return (
    <main className="min-h-full bg-sky-wash py-12">
      <div className="mx-auto max-w-4xl space-y-6 px-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="space-y-2">
            <Badge tone="blue" shape="sticker" tilt="left">
              <Activity className="size-3.5" aria-hidden="true" />
              SYSTEM HEALTH · 系統連線檢查
            </Badge>
            <h1 className="text-3xl font-extrabold tracking-tight sm:text-4xl">
              API 與服務健康狀態
            </h1>
            <p className="text-sm font-medium text-carbon/80">
              即時檢測前端與 Node.js 後端（<code>/api/health</code>）、SQLite 資料庫及 Azure OpenAI 環境變數設定狀態。
            </p>
          </div>

          <Button
            variant="primary"
            onClick={handleManualRecheck}
            disabled={isChecking}
          >
            <RefreshCw
              className={isChecking ? 'size-4 animate-spin' : 'size-4'}
              aria-hidden="true"
            />
            {isChecking ? '檢查中...' : '重新檢查連線'}
          </Button>
        </div>

        <Card
          surface={isOnline ? 'mint' : isChecking ? 'white' : 'lavender'}
          radius="xl"
          padding="lg"
        >
          <CardHeader>
            <div className="flex items-center gap-3">
              <span className="inline-flex size-12 items-center justify-center rounded-full border border-carbon bg-paper-white">
                {isOnline ? (
                  <CheckCircle2 className="size-6 text-carbon" aria-hidden="true" />
                ) : isChecking ? (
                  <Wifi className="size-6 text-carbon" aria-hidden="true" />
                ) : (
                  <ServerCrash className="size-6 text-carbon" aria-hidden="true" />
                )}
              </span>
              <div>
                <CardTitle size="lg">
                  {isOnline
                    ? '後端 API 連線正常（Online）'
                    : isChecking
                      ? '正在檢查後端 API 狀態...'
                      : '後端 API 目前尚未連線（Offline）'}
                </CardTitle>
                <CardDescription>
                  {state.checkedAt
                    ? `最後檢查時間：${state.checkedAt}`
                    : '正在發送健康檢查請求'}
                  {state.latencyMs !== null ? ` · 回應延遲 ${state.latencyMs} ms` : ''}
                </CardDescription>
              </div>
            </div>

            <Badge
              tone={isOnline ? 'carbon' : isChecking ? 'sunburst' : 'ember'}
              size="lg"
            >
              {isOnline ? 'HEALTHY' : isChecking ? 'CHECKING' : 'OFFLINE'}
            </Badge>
          </CardHeader>

          <CardContent>
            {isOnline && state.payload ? (
              <div className="grid gap-4 sm:grid-cols-3">
                <Card surface="white" radius="md" padding="sm">
                  <div className="flex items-center gap-2 text-xs font-bold text-carbon/70">
                    <Database className="size-4" aria-hidden="true" />
                    SQLite 應用資料庫
                  </div>
                  <p className="mt-2 text-lg font-extrabold">
                    {state.payload.database === 'connected' ? '已連線就緒' : String(state.payload.database ?? '已回應')}
                  </p>
                </Card>

                <Card surface="white" radius="md" padding="sm">
                  <div className="flex items-center gap-2 text-xs font-bold text-carbon/70">
                    <Sparkles className="size-4" aria-hidden="true" />
                    Azure OpenAI 設定
                  </div>
                  <p className="mt-2 text-lg font-extrabold">
                    {state.payload.azure_openai_configured ? '環境變數已設定' : '尚未設定金鑰'}
                  </p>
                </Card>

                <Card surface="white" radius="md" padding="sm">
                  <div className="flex items-center gap-2 text-xs font-bold text-carbon/70">
                    <Wifi className="size-4" aria-hidden="true" />
                    硬體推播驗證
                  </div>
                  <p className="mt-2 text-lg font-extrabold">
                    {state.payload.device_token_configured !== false ? '已啟用保護' : '未設定'}
                  </p>
                </Card>
              </div>
            ) : !isChecking ? (
              <Card surface="white" radius="md" padding="md">
                <p className="text-sm font-bold text-carbon">
                  連線提示：{state.errorMessage}
                </p>
                <p className="mt-1.5 text-xs font-medium leading-relaxed text-carbon/75">
                  前端頁面目前可正常獨立瀏覽；待 Node.js 後端於本機 Port 3001 啟動後，點擊右上角「重新檢查連線」即可看到即時綠燈狀態。
                </p>
              </Card>
            ) : null}
          </CardContent>

          <CardFooter>
            <p className="text-xs font-medium text-carbon/75">
              註：<code>/api/health</code> 僅檢查設定欄位與本機資料庫狀態，不會實際呼叫外部 Azure API 或暴露任何私密金鑰。
            </p>
            <Button as={Link} to="/" variant="secondary" size="sm">
              返回專案首頁
            </Button>
          </CardFooter>
        </Card>
      </div>
    </main>
  )
}
