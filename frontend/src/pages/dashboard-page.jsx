import { useCallback, useEffect, useRef, useState } from 'react'
import {
  Bot,
  Droplets,
  Radio,
  RefreshCw,
  Ruler,
  ScanFace,
  SlidersHorizontal,
  Weight,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import { AnalysisCard } from '@/components/ai/analysis-card'
import { DailyProgressCard } from '@/components/dashboard/daily-progress-card'
import { ProfileModal } from '@/components/dashboard/profile-modal'
import { RecordsTable } from '@/components/dashboard/records-table'
import { TimeSlotChart } from '@/components/dashboard/time-slot-chart'
import { WeeklyTrendChart } from '@/components/dashboard/weekly-trend-chart'
import {
  Badge,
  Button,
  Card,
  CardHeader,
  CardTitle,
} from '@/components/ui'
import { ApiError, statsApi, waterRecordsApi } from '@/lib/api'
import { formatMl, GOAL_SOURCE_LABELS } from '@/lib/hydration'
import { useAuth } from '@/lib/use-auth'

const PAGE_LIMIT = 8

function formatSyncTime() {
  return new Date().toLocaleTimeString('zh-TW', { hour12: false })
}

export function DashboardPage({ pollIntervalMs = 10000 } = {}) {
  const { user, updateProfile } = useAuth()
  const [profileOpen, setProfileOpen] = useState(false)
  const [savedNotice, setSavedNotice] = useState(null)

  const [overview, setOverview] = useState(null)
  const [recordsPage, setRecordsPage] = useState({
    items: [],
    total: 0,
    limit: PAGE_LIMIT,
    offset: 0,
    has_more: false,
  })
  const [offset, setOffset] = useState(0)
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [fetchError, setFetchError] = useState(null)
  const [autoRefresh, setAutoRefresh] = useState(true)
  const [lastSyncedAt, setLastSyncedAt] = useState(null)

  const inFlightRef = useRef(false)
  const offsetRef = useRef(0)

  useEffect(() => {
    offsetRef.current = offset
  }, [offset])

  const loadDashboardData = useCallback(async (targetOffset) => {
    const [overviewData, recordsData] = await Promise.all([
      statsApi.overview(7),
      waterRecordsApi.list({ limit: PAGE_LIMIT, offset: targetOffset }),
    ])
    return { overviewData, recordsData }
  }, [])

  useEffect(() => {
    let active = true
    inFlightRef.current = true
    loadDashboardData(0)
      .then(({ overviewData, recordsData }) => {
        if (!active) {
          return
        }
        setOverview(overviewData)
        setRecordsPage(recordsData)
        setFetchError(null)
        setLastSyncedAt(formatSyncTime())
        setLoading(false)
      })
      .catch((error) => {
        if (!active) {
          return
        }
        setFetchError(
          error instanceof ApiError
            ? error.message
            : '載入飲水統計失敗，請稍後重試',
        )
        setLoading(false)
      })
      .finally(() => {
        inFlightRef.current = false
      })
    return () => {
      active = false
    }
  }, [loadDashboardData])

  useEffect(() => {
    if (!autoRefresh || pollIntervalMs <= 0) {
      return undefined
    }

    let active = true
    const timerId = window.setInterval(async () => {
      if (!active || document.hidden || inFlightRef.current) {
        return
      }
      inFlightRef.current = true
      try {
        const { overviewData, recordsData } = await loadDashboardData(offsetRef.current)
        if (!active) {
          return
        }
        setOverview(overviewData)
        setRecordsPage(recordsData)
        setLastSyncedAt(formatSyncTime())
      } catch {
        // Silent background polling failure; user still sees current data or can manually refresh
      } finally {
        inFlightRef.current = false
      }
    }, pollIntervalMs)

    return () => {
      active = false
      window.clearInterval(timerId)
    }
  }, [autoRefresh, pollIntervalMs, loadDashboardData])

  async function handleRefresh() {
    inFlightRef.current = true
    setRefreshing(true)
    setFetchError(null)
    try {
      const { overviewData, recordsData } = await loadDashboardData(offset)
      setOverview(overviewData)
      setRecordsPage(recordsData)
      setLastSyncedAt(formatSyncTime())
    } catch (error) {
      setFetchError(
        error instanceof ApiError
          ? error.message
          : '重新整理飲水數據失敗，請稍後重試',
      )
    } finally {
      inFlightRef.current = false
      setRefreshing(false)
    }
  }

  async function handlePageChange(nextOffset) {
    setRefreshing(true)
    setFetchError(null)
    try {
      const recordsData = await waterRecordsApi.list({
        limit: PAGE_LIMIT,
        offset: nextOffset,
      })
      setOffset(nextOffset)
      setRecordsPage(recordsData)
    } catch (error) {
      setFetchError(
        error instanceof ApiError ? error.message : '載入分頁明細失敗',
      )
    } finally {
      setRefreshing(false)
    }
  }

  async function handleSaveProfile(patch) {
    await updateProfile(patch)
    setSavedNotice('個人身體數值與每日飲水目標已更新！')
    try {
      const overviewData = await statsApi.overview(7)
      setOverview(overviewData)
    } catch {
      // Profile already saved; keep existing overview if transient error
    }
  }

  const isDemoAccount = user?.username === 'demo' || user?.face_person_id == null
  const goalLabel = GOAL_SOURCE_LABELS[user?.goal_source] ?? GOAL_SOURCE_LABELS.default
  const totalCount7d = overview?.summary_7d?.total_count ?? 0

  return (
    <main className="bg-sky-wash py-8 sm:py-12">
      <div className="mx-auto max-w-6xl space-y-6 px-4 sm:px-6">
        <div className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
          <div className="space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone="blue" shape="sticker" tilt="left">
                PERSONAL HYDRATION
              </Badge>
              {isDemoAccount ? (
                <Badge tone="sunburst" size="sm">
                  展示範例模式 · 內建 7 天示範數據
                </Badge>
              ) : (
                <Badge tone="mint" size="sm">
                  Face ID #{user.face_person_id} · 真實飲水機資料
                </Badge>
              )}
            </div>
            <h1 className="text-3xl font-extrabold tracking-tight sm:text-4xl">
              歡迎回來，{user?.display_name}
            </h1>
            <p className="text-sm font-medium text-carbon/80">
              帳號 @{user?.username} ·{' '}
              {isDemoAccount
                ? '此帳號內建完整 7 天示範數據供展示；真實組員數據獨立儲存於 rytsai / cychen / jmtsai'
                : '僅顯示您個人的身體數值與飲水機實測取水紀錄'}
              {lastSyncedAt ? ` · 上次同步 ${lastSyncedAt}` : ''}
            </p>
          </div>

          <div className="flex flex-wrap gap-2">
            <Button
              variant="secondary"
              size="md"
              disabled={refreshing || loading}
              onClick={handleRefresh}
            >
              <RefreshCw
                className={refreshing ? 'size-4 animate-spin' : 'size-4'}
                aria-hidden="true"
              />
              {refreshing ? '更新中...' : '重新整理'}
            </Button>
            <Button
              variant={autoRefresh ? 'secondary' : 'ghost'}
              size="md"
              aria-pressed={autoRefresh}
              onClick={() => setAutoRefresh((prev) => !prev)}
            >
              <Radio className="size-4" aria-hidden="true" />
              {autoRefresh ? '自動更新：開' : '自動更新：關'}
            </Button>
            <Button
              variant="primary"
              size="md"
              onClick={() => {
                setSavedNotice(null)
                setProfileOpen(true)
              }}
            >
              <SlidersHorizontal className="size-4" aria-hidden="true" />
              編輯身體數值
            </Button>
            <Button as={Link} to="/ai" variant="violet" size="md">
              <Bot className="size-4" aria-hidden="true" />
              AI 飲水顧問
            </Button>
          </div>
        </div>

        {savedNotice ? (
          <Card surface="mint" radius="md" padding="sm">
            <p role="status" className="text-sm font-bold">
              {savedNotice}
            </p>
          </Card>
        ) : null}

        {fetchError ? (
          <Card surface="lavender" radius="md" padding="sm">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <p role="alert" className="text-sm font-bold text-ember">
                {fetchError}
              </p>
              <Button variant="secondary" size="sm" onClick={handleRefresh}>
                重試載入
              </Button>
            </div>
          </Card>
        ) : null}

        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Card surface="white" radius="lg" padding="md">
            <CardHeader>
              <CardTitle>身高</CardTitle>
              <Ruler className="size-5 text-carbon/70" aria-hidden="true" />
            </CardHeader>
            <p className="text-3xl font-extrabold tabular-nums">
              {user?.height_cm != null ? `${user.height_cm} cm` : '尚未設定'}
            </p>
            <p className="mt-1 text-xs font-medium text-carbon/70">個人基本生理資料</p>
          </Card>

          <Card surface="white" radius="lg" padding="md">
            <CardHeader>
              <CardTitle>體重</CardTitle>
              <Weight className="size-5 text-carbon/70" aria-hidden="true" />
            </CardHeader>
            <p className="text-3xl font-extrabold tabular-nums">
              {user?.weight_kg != null ? `${user.weight_kg} kg` : '尚未設定'}
            </p>
            <p className="mt-1 text-xs font-medium text-carbon/70">用於換算每日建議補水量</p>
          </Card>

          <Card surface="sunburst" radius="lg" padding="md">
            <CardHeader>
              <CardTitle>每日目標</CardTitle>
              <Droplets className="size-5 text-carbon" aria-hidden="true" />
            </CardHeader>
            <p className="text-3xl font-extrabold tabular-nums">
              {formatMl(user?.effective_daily_goal_ml)}
            </p>
            <div className="mt-2">
              <Badge tone="carbon" size="sm">
                {goalLabel}
              </Badge>
            </div>
          </Card>

          <Card surface="lavender" radius="lg" padding="md">
            <CardHeader>
              <CardTitle>裝置與權限</CardTitle>
              <ScanFace className="size-5 text-carbon/75" aria-hidden="true" />
            </CardHeader>
            <p className="text-2xl font-extrabold tabular-nums">
              {isDemoAccount ? '展示專用帳號' : `Face ID #${user.face_person_id}`}
            </p>
            <p className="mt-1 text-xs font-bold text-carbon/80">
              {isDemoAccount ? '不與硬體辨識事件混用' : '已啟用本人資料隔離'}
            </p>
          </Card>
        </div>

        {loading && !overview ? (
          <Card surface="white" radius="xl" padding="lg">
            <p role="status" className="text-center text-sm font-bold">
              正在載入個人飲水分析圖表...
            </p>
          </Card>
        ) : overview ? (
          <div className="space-y-6">
            {overview.summary_7d?.estimated_count > 0 && (
              <p className="rounded-card border border-carbon bg-sunburst px-4 py-3 text-sm font-bold">
                近 7 天飲水統計包含 {overview.summary_7d.estimated_count} 筆估計水量。
              </p>
            )}
            <div className="grid gap-6 lg:grid-cols-12">
              <div className="flex lg:col-span-5">
                <DailyProgressCard
                  today={overview.today}
                  summary7d={overview.summary_7d}
                  windowDays={overview.window_days}
                />
              </div>
              <div className="flex lg:col-span-7">
                <WeeklyTrendChart
                  weekly={overview.weekly}
                  goalMl={overview.today.goal_ml}
                  totalCount={totalCount7d}
                />
              </div>
            </div>

            <TimeSlotChart
              timeSlots={overview.time_slots}
              dominantSlot={overview.summary_7d?.dominant_slot}
              totalCount={totalCount7d}
            />

            <RecordsTable
              items={recordsPage.items}
              total={recordsPage.total}
              limit={recordsPage.limit}
              offset={offset}
              hasMore={recordsPage.has_more}
              loading={refreshing}
              onPageChange={handlePageChange}
            />

            <AnalysisCard days={7} showAdvisorLink />
          </div>
        ) : null}
      </div>

      <ProfileModal
        open={profileOpen}
        onClose={() => setProfileOpen(false)}
        user={user}
        onSave={handleSaveProfile}
      />
    </main>
  )
}
