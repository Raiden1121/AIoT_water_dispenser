import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { AppRoutes } from '@/App'
import { RecordsTable } from '@/components/dashboard/records-table'

function jsonResponse(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'content-type': 'application/json' },
  })
}

function buildPopulatedOverview({ todayMl = 1350, todayCount = 4, goalMl = 2145 } = {}) {
  const completionPct = Math.round((todayMl / goalMl) * 100)
  return {
    timezone: 'Asia/Taipei',
    window_days: 7,
    today: {
      date: '2026-12-08',
      total_ml: todayMl,
      count: todayCount,
      goal_ml: goalMl,
      completion_pct: completionPct,
      remaining_ml: Math.max(0, goalMl - todayMl),
      goal_reached: todayMl >= goalMl,
    },
    weekly: [
      { date: '2026-12-02', label: '12/02', weekday: '三', total_ml: 2260, count: 6, goal_ml: goalMl, goal_reached: true },
      { date: '2026-12-03', label: '12/03', weekday: '四', total_ml: 1810, count: 5, goal_ml: goalMl, goal_reached: false },
      { date: '2026-12-04', label: '12/04', weekday: '五', total_ml: 2350, count: 6, goal_ml: goalMl, goal_reached: true },
      { date: '2026-12-05', label: '12/05', weekday: '六', total_ml: 1940, count: 5, goal_ml: goalMl, goal_reached: false },
      { date: '2026-12-06', label: '12/06', weekday: '日', total_ml: 2290, count: 6, goal_ml: goalMl, goal_reached: true },
      { date: '2026-12-07', label: '12/07', weekday: '一', total_ml: 2180, count: 6, goal_ml: goalMl, goal_reached: true },
      { date: '2026-12-08', label: '12/08', weekday: '二', total_ml: todayMl, count: todayCount, goal_ml: goalMl, goal_reached: todayMl >= goalMl },
    ],
    time_slots: [
      { key: 'morning', label: '晨間', range: '05:00–11:00', total_ml: 4200, count: 12, share_pct: 30 },
      { key: 'afternoon', label: '午後', range: '11:00–17:00', total_ml: 5200, count: 14, share_pct: 37 },
      { key: 'evening', label: '傍晚', range: '17:00–22:00', total_ml: 3100, count: 8, share_pct: 22 },
      { key: 'night', label: '夜間', range: '22:00–05:00', total_ml: 1680, count: 4, share_pct: 11 },
    ],
    summary_7d: {
      total_ml: 14180,
      total_count: 38,
      avg_daily_ml: 2026,
      avg_per_dispense_ml: 373,
      days_met_goal: 4,
      active_days: 7,
      dominant_slot: 'afternoon',
    },
  }
}

function makeRecord(id, volumeMl, stopReason, pulses) {
  return {
    id,
    session_id: `rec-${id}`,
    user_id: 4,
    volume_ml: volumeMl,
    pulses,
    started_at: '2026-12-08T03:30:00.000Z',
    ended_at: '2026-12-08T03:30:14.000Z',
    duration_seconds: 14,
    stop_reason: stopReason,
  }
}

it('labels estimated mL in desktop and mobile water records', () => {
  render(<RecordsTable items={[{
    ...makeRecord(1, 262.4, 'completed', 1210), measurement_status: 'estimated',
  }]} total={1} />)
  expect(screen.getAllByText('估計')).toHaveLength(2)
})

describe('Batch 3B Dashboard Analytics (Demo Showcase vs. Real Member Empty/Error States)', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('renders 4 analytics modules for demo account, supports pagination, live refresh, and goal recalculation', async () => {
    const user = userEvent.setup()
    let demoUser = {
      id: 4,
      username: 'demo',
      display_name: '展示範例帳號',
      face_person_id: null,
      height_cm: 170,
      weight_kg: 65,
      daily_goal_ml: null,
      effective_daily_goal_ml: 2145,
      goal_source: 'weight_formula',
    }

    let currentTodayMl = 1350
    let currentTodayCount = 4
    const page1Items = [
      makeRecord(10, 410, 'level_reached', 1845),
      makeRecord(9, 380, 'cup_removed', 1710),
    ]
    const page2Items = [makeRecord(2, 290, 'completed', 1305)]

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init = {}) => {
      const url = typeof input === 'string' ? input : input.url
      const method = (init.method ?? 'GET').toUpperCase()

      if (url.endsWith('/api/auth/me') && method === 'GET') {
        return jsonResponse({ user: demoUser })
      }
      if (url.includes('/api/me/stats/overview') && method === 'GET') {
        return jsonResponse(
          buildPopulatedOverview({
            todayMl: currentTodayMl,
            todayCount: currentTodayCount,
            goalMl: demoUser.effective_daily_goal_ml,
          }),
        )
      }
      if (url.includes('/api/me/water-records') && method === 'GET') {
        const parsed = new URL(url, 'http://localhost')
        const offset = Number(parsed.searchParams.get('offset') ?? '0')
        if (offset >= 8) {
          return jsonResponse({
            items: page2Items,
            total: 10,
            limit: 8,
            offset: 8,
            has_more: false,
          })
        }
        return jsonResponse({
          items: page1Items,
          total: 10,
          limit: 8,
          offset: 0,
          has_more: true,
        })
      }
      if (url.endsWith('/api/me/profile') && method === 'PATCH') {
        const body = JSON.parse(init.body)
        demoUser = {
          ...demoUser,
          weight_kg: body.weight_kg,
          effective_daily_goal_ml: Math.round(body.weight_kg * 33),
        }
        return jsonResponse({ user: demoUser })
      }
      return jsonResponse({ error: 'NOT_FOUND' }, 404)
    })

    render(
      <MemoryRouter initialEntries={['/dashboard']}>
        <AppRoutes />
      </MemoryRouter>,
    )

    // 1. Showcase badge & DailyProgressCard (wait for async overview + records fetch)
    expect(await screen.findByText('展示範例模式 · 內建 7 天示範數據')).toBeInTheDocument()
    expect(await screen.findByText('今日飲水達成率')).toBeInTheDocument()
    expect(screen.getByText('63%')).toBeInTheDocument()
    expect(screen.getByText('1,350 mL')).toBeInTheDocument()
    expect(screen.getByText('今日取水 4 次')).toBeInTheDocument()

    // 2. WeeklyTrendChart & TimeSlotChart
    expect(screen.getByText('近 7 天飲水趨勢')).toBeInTheDocument()
    expect(screen.getByText('目標虛線 2,145 mL')).toBeInTheDocument()
    expect(screen.getByText('一日四時段補水分佈')).toBeInTheDocument()
    expect(screen.getByText('37%')).toBeInTheDocument()
    expect(screen.getByText('最常補水')).toBeInTheDocument()

    // 3. RecordsTable + Pagination
    expect(screen.getByText('共 10 筆')).toBeInTheDocument()
    expect(screen.getAllByText('410 mL').length).toBeGreaterThan(0)
    expect(screen.getAllByText('滿水自動停泵').length).toBeGreaterThan(0)
    expect(screen.getAllByText('中途移杯停止').length).toBeGreaterThan(0)

    await user.click(screen.getByRole('button', { name: '下一頁' }))
    expect(await screen.findAllByText('290 mL')).not.toHaveLength(0)
    expect(screen.getByText('第 2 / 2 頁')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: '上一頁' }))
    expect(await screen.findAllByText('410 mL')).not.toHaveLength(0)

    // 4. Simulate a newly dispensed 250 mL event & click 重新整理
    currentTodayMl = 1600
    currentTodayCount = 5
    await user.click(screen.getByRole('button', { name: '重新整理' }))
    expect(await screen.findByText('1,600 mL')).toBeInTheDocument()
    expect(screen.getByText('今日取水 5 次')).toBeInTheDocument()

    // 5. Updating weight via ProfileModal updates goal reference line in overview
    await user.click(screen.getByRole('button', { name: '編輯身體數值' }))
    const dialog = screen.getByRole('dialog', { name: '編輯個人身體數值' })
    const weightInput = within(dialog).getByLabelText('體重')
    await user.clear(weightInput)
    await user.type(weightInput, '70')
    await user.click(within(dialog).getByRole('button', { name: '儲存設定' }))

    await waitFor(() => {
      expect(screen.getByText('目標虛線 2,310 mL')).toBeInTheDocument()
    })
  })

  it('renders clean empty states for real team member with 0 hardware records yet', async () => {
    const realMember = {
      id: 1,
      username: 'rytsai',
      display_name: '蔡瑞陽',
      face_person_id: 1,
      height_cm: 174,
      weight_kg: 68,
      daily_goal_ml: null,
      effective_daily_goal_ml: 2244,
      goal_source: 'weight_formula',
    }

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = typeof input === 'string' ? input : input.url
      if (url.endsWith('/api/auth/me')) {
        return jsonResponse({ user: realMember })
      }
      if (url.includes('/api/me/stats/overview')) {
        return jsonResponse({
          timezone: 'Asia/Taipei',
          window_days: 7,
          today: {
            date: '2026-12-08',
            total_ml: 0,
            count: 0,
            goal_ml: 2244,
            completion_pct: 0,
            remaining_ml: 2244,
            goal_reached: false,
          },
          weekly: [],
          time_slots: [],
          summary_7d: {
            total_ml: 0,
            total_count: 0,
            avg_daily_ml: 0,
            avg_per_dispense_ml: 0,
            days_met_goal: 0,
            active_days: 0,
            dominant_slot: null,
          },
        })
      }
      if (url.includes('/api/me/water-records')) {
        return jsonResponse({ items: [], total: 0, limit: 8, offset: 0, has_more: false })
      }
      return jsonResponse({ error: 'NOT_FOUND' }, 404)
    })

    render(
      <MemoryRouter initialEntries={['/dashboard']}>
        <AppRoutes />
      </MemoryRouter>,
    )

    expect(await screen.findByText('Face ID #1 · 真實飲水機資料')).toBeInTheDocument()
    expect(await screen.findByText('0%')).toBeInTheDocument()
    expect(
      screen.getByText('今日尚無取水紀錄，快拿環保杯去小水滴喝第一杯水吧！'),
    ).toBeInTheDocument()
    expect(
      screen.getByText('尚無近 7 天取水數據，完成取水後將自動繪製每日趨勢柱狀圖。'),
    ).toBeInTheDocument()
    expect(
      screen.getByText('尚無時段分佈資料，累積取水後將自動分析您的早／午／晚／夜喝水節奏。'),
    ).toBeInTheDocument()
    expect(
      screen.getByText(
        '目前尚無取水明細。於小水滴飲水機完成臉部辨識並取水後，紀錄會即時顯示於此。',
      ),
    ).toBeInTheDocument()
  })

  it('displays error banner when stats API fails and recovers on retry', async () => {
    const user = userEvent.setup()
    let failStats = true

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = typeof input === 'string' ? input : input.url
      if (url.endsWith('/api/auth/me')) {
        return jsonResponse({
          user: {
            id: 1,
            username: 'rytsai',
            display_name: '蔡瑞陽',
            face_person_id: 1,
            height_cm: 174,
            weight_kg: 68,
            daily_goal_ml: null,
            effective_daily_goal_ml: 2244,
            goal_source: 'weight_formula',
          },
        })
      }
      if (url.includes('/api/me/stats/overview')) {
        if (failStats) {
          return jsonResponse({ error: 'INTERNAL_SERVER_ERROR', message: '統計服務暫時異常' }, 500)
        }
        return jsonResponse(buildPopulatedOverview({ todayMl: 500, todayCount: 2, goalMl: 2244 }))
      }
      if (url.includes('/api/me/water-records')) {
        return jsonResponse({ items: [], total: 0, limit: 8, offset: 0, has_more: false })
      }
      return jsonResponse({ error: 'NOT_FOUND' }, 404)
    })

    render(
      <MemoryRouter initialEntries={['/dashboard']}>
        <AppRoutes />
      </MemoryRouter>,
    )

    expect(await screen.findByRole('alert')).toHaveTextContent('統計服務暫時異常')

    failStats = false
    await user.click(screen.getByRole('button', { name: '重試載入' }))
    expect(await screen.findByText('500 mL')).toBeInTheDocument()
  })
})
