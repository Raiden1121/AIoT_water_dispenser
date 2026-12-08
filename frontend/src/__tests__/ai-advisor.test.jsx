import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { AppRoutes } from '@/App'
import { AuthProvider } from '@/components/auth/auth-provider'
import { DashboardPage } from '@/pages/dashboard-page'

function jsonResponse(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'content-type': 'application/json' },
  })
}

function createDemoUser() {
  return {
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
}

function buildOverview({ todayMl = 1350, todayCount = 4, goalMl = 2145 } = {}) {
  return {
    timezone: 'Asia/Taipei',
    window_days: 7,
    today: {
      date: '2026-12-08',
      total_ml: todayMl,
      count: todayCount,
      goal_ml: goalMl,
      completion_pct: Math.round((todayMl / goalMl) * 100),
      remaining_ml: Math.max(0, goalMl - todayMl),
      goal_reached: todayMl >= goalMl,
    },
    weekly: [
      {
        date: '2026-12-08',
        label: '12/08',
        weekday: '二',
        total_ml: todayMl,
        count: todayCount,
        goal_ml: goalMl,
        goal_reached: todayMl >= goalMl,
      },
    ],
    time_slots: [
      {
        key: 'afternoon',
        label: '午後',
        range: '11:00–17:00',
        total_ml: todayMl,
        count: todayCount,
        share_pct: 100,
      },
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

describe('Batch 4B AI Hydration Analysis Card, Guardrail Chat, and Dashboard Auto-Polling', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('triggers MVP AnalysisCard on demand on /dashboard, handles error retry, and avoids auto-calling Azure on load', async () => {
    const user = userEvent.setup()
    let failFirstAnalyze = true
    const analyzeSpy = vi.fn(() => {
      if (failFirstAnalyze) {
        return jsonResponse(
          { error: 'AI_TIMEOUT', message: '連線 Azure OpenAI 逾時，請稍後重試' },
          504,
        )
      }
      return jsonResponse({
        source: 'azure_openai',
        model: 'gpt-4.1-mini',
        fallback_notice: null,
        generated_at: '2026-12-08T07:40:00.000Z',
        window_days: 7,
        analysis: {
          headline: '午後補水穩定，晚間再補足即可達標',
          summary: '您近 7 天平均每日飲水 2,026 mL，今日已完成 63%。',
          goal_explanation: '依您的體重 65 kg × 33 mL 換算每日目標為 2,145 mL。',
          hydration_status: 'on_track',
          tips: [
            { title: '傍晚補足最後 795 mL', detail: '可分 2 次每次約 400 mL 補齊。' },
            { title: '保持午後定時裝水', detail: '午後佔全天 37%，節奏相當理想。' },
            { title: '睡前 2 小時減量', detail: '避免夜間頻繁起床上廁所影響睡眠。' },
          ],
        },
      })
    })

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init = {}) => {
      const url = typeof input === 'string' ? input : input.url
      const method = (init.method ?? 'GET').toUpperCase()
      if (url.endsWith('/api/auth/me')) {
        return jsonResponse({ user: createDemoUser() })
      }
      if (url.includes('/api/me/stats/overview')) {
        return jsonResponse(buildOverview())
      }
      if (url.includes('/api/me/water-records')) {
        return jsonResponse({ items: [], total: 0, limit: 8, offset: 0, has_more: false })
      }
      if (url.endsWith('/api/me/ai/analyze') && method === 'POST') {
        return analyzeSpy()
      }
      return jsonResponse({ error: 'NOT_FOUND' }, 404)
    })

    render(
      <MemoryRouter initialEntries={['/dashboard']}>
        <AppRoutes />
      </MemoryRouter>,
    )

    expect(await screen.findByText('AI 個人飲水分析（MVP）')).toBeInTheDocument()
    // Should NOT automatically call Azure OpenAI before user clicks analyze
    expect(analyzeSpy).not.toHaveBeenCalled()

    await user.click(screen.getByRole('button', { name: '產生個人飲水分析' }))
    expect(analyzeSpy).toHaveBeenCalledTimes(1)
    expect(await screen.findByRole('alert')).toHaveTextContent('連線 Azure OpenAI 逾時')

    failFirstAnalyze = false
    await user.click(screen.getByRole('button', { name: '重試分析' }))
    expect(analyzeSpy).toHaveBeenCalledTimes(2)

    expect(
      await screen.findByText('午後補水穩定，晚間再補足即可達標'),
    ).toBeInTheDocument()
    expect(screen.getByText('節奏穩定進行中')).toBeInTheDocument()
    expect(screen.getByText('Azure OpenAI · gpt-4.1-mini')).toBeInTheDocument()
    expect(screen.getByText('傍晚補足最後 795 mL')).toBeInTheDocument()
    expect(screen.getByText('保持午後定時裝水')).toBeInTheDocument()
    expect(screen.getByText('睡前 2 小時減量')).toBeInTheDocument()
  })

  it('auto-polls /dashboard overview in background and stops polling when toggled off', async () => {
    const user = userEvent.setup()
    let currentTodayMl = 1350
    let currentTodayCount = 4
    let overviewCalls = 0

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = typeof input === 'string' ? input : input.url
      if (url.endsWith('/api/auth/me')) {
        return jsonResponse({ user: createDemoUser() })
      }
      if (url.includes('/api/me/stats/overview')) {
        overviewCalls += 1
        if (overviewCalls >= 2) {
          currentTodayMl = 1650
          currentTodayCount = 5
        }
        return jsonResponse(
          buildOverview({ todayMl: currentTodayMl, todayCount: currentTodayCount }),
        )
      }
      if (url.includes('/api/me/water-records')) {
        return jsonResponse({ items: [], total: 0, limit: 8, offset: 0, has_more: false })
      }
      return jsonResponse({ error: 'NOT_FOUND' }, 404)
    })

    render(
      <MemoryRouter initialEntries={['/dashboard']}>
        <AuthProvider>
          <DashboardPage pollIntervalMs={40} />
        </AuthProvider>
      </MemoryRouter>,
    )

    expect(await screen.findByText('1,350 mL')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '自動更新：開' })).toHaveAttribute(
      'aria-pressed',
      'true',
    )

    // Background polling picks up updated intake automatically without clicking 重新整理
    expect(await screen.findByText('1,650 mL')).toBeInTheDocument()
    expect(screen.getByText('今日取水 5 次')).toBeInTheDocument()

    // Turning auto-refresh off stops further interval fetches
    await user.click(screen.getByRole('button', { name: '自動更新：開' }))
    expect(screen.getByRole('button', { name: '自動更新：關' })).toHaveAttribute(
      'aria-pressed',
      'false',
    )

    const callsWhenPaused = overviewCalls
    await new Promise((resolve) => setTimeout(resolve, 120))
    expect(overviewCalls).toBe(callsWhenPaused)
  })

  it('renders /ai page status, explicit fallback notice, and multi-turn Guardrail chat workflow', async () => {
    const user = userEvent.setup()
    const chatRequests = []
    let chatTurn = 0

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init = {}) => {
      const url = typeof input === 'string' ? input : input.url
      const method = (init.method ?? 'GET').toUpperCase()
      const body = init.body ? JSON.parse(init.body) : undefined

      if (url.endsWith('/api/auth/me')) {
        return jsonResponse({ user: createDemoUser() })
      }
      if (url.endsWith('/api/health')) {
        return jsonResponse({
          status: 'ok',
          azure_openai_configured: true,
          ai_fallback_mode: false,
        })
      }
      if (url.includes('/api/me/stats/overview')) {
        return jsonResponse(buildOverview())
      }
      if (url.endsWith('/api/me/ai/analyze') && method === 'POST') {
        return jsonResponse({
          source: 'fallback_rule',
          model: 'offline-rule-engine',
          fallback_notice:
            'Azure OpenAI 連線失敗，已依 AI_FALLBACK_MODE=true 切換為離線規則摘要（非真實 AI 回應）',
          generated_at: '2026-12-08T07:45:00.000Z',
          window_days: 7,
          analysis: {
            headline: '今日已喝 1,350 mL',
            summary: '離線規則摘要內容。',
            goal_explanation: '依體重換算 2,145 mL。',
            hydration_status: 'on_track',
            tips: [
              { title: '補足缺口', detail: '分次補足剩餘 795 mL。' },
              { title: '分散時段', detail: '保持早午晚均衡飲水。' },
              { title: '使用環保杯', detail: '減少一次性塑膠瓶。' },
            ],
          },
        })
      }
      if (url.endsWith('/api/me/ai/chat') && method === 'POST') {
        chatRequests.push(body)
        chatTurn += 1

        if (chatTurn === 1) {
          return jsonResponse({
            source: 'azure_openai',
            model: 'gpt-4.1-mini',
            fallback_notice: null,
            guardrail_triggered: false,
            guardrail_reason: null,
            reply: '根據您的近 7 天紀錄，夜間時段補水比例最低，建議睡前 2 小時前先小口補齊。',
            suggested_followups: ['小水滴如何計算每次出水量？'],
          })
        }

        if (chatTurn === 2) {
          return jsonResponse({
            source: 'guardrail',
            model: 'gpt-4.1-mini',
            fallback_notice: null,
            guardrail_triggered: true,
            guardrail_reason: 'off_topic',
            reply:
              '我是小水滴 AI 飲水顧問，僅能回答飲水與小水滴專案相關問題，無法推薦股票喔！',
            suggested_followups: ['我今天喝水表現如何？'],
          })
        }

        if (chatTurn === 3) {
          return jsonResponse(
            { error: 'AI_UPSTREAM_ERROR', message: '無法連線至 Azure OpenAI 服務' },
            502,
          )
        }

        return jsonResponse({
          source: 'azure_openai',
          model: 'gpt-4.1-mini',
          fallback_notice: null,
          guardrail_triggered: false,
          guardrail_reason: null,
          reply: '小水滴透過 YF-S401 流量計即時換算每次出水量。',
          suggested_followups: [],
        })
      }

      return jsonResponse({ error: 'NOT_FOUND' }, 404)
    })

    render(
      <MemoryRouter initialEntries={['/ai']}>
        <AppRoutes />
      </MemoryRouter>,
    )

    expect(
      await screen.findByRole('heading', { level: 1, name: '小水滴 AI 飲水顧問' }),
    ).toBeInTheDocument()
    expect(await screen.findByText('Azure OpenAI 已連線')).toBeInTheDocument()
    expect(screen.getByText('Guardrail 主題守則')).toBeInTheDocument()

    // Trigger MVP analyze and confirm explicit fallback_notice renders clearly
    await user.click(screen.getByRole('button', { name: '產生 AI 分析' }))
    expect(await screen.findByText('離線規則摘要')).toBeInTheDocument()
    expect(
      screen.getByText(/已依 AI_FALLBACK_MODE=true 切換為離線規則摘要/),
    ).toBeInTheDocument()

    // 1. Click quick-prompt pill -> receives normal AI response & updates suggested follow-ups
    await user.click(
      screen.getByRole('button', { name: '依我近 7 天喝水紀錄，哪個時段最需要補水？' }),
    )
    expect(
      await screen.findByText(/夜間時段補水比例最低/),
    ).toBeInTheDocument()
    expect(chatRequests[0].history).toEqual([])
    expect(
      await screen.findByRole('button', { name: '小水滴如何計算每次出水量？' }),
    ).toBeInTheDocument()

    // 2. Ask off-topic question -> includes prior turns (without welcome message) and shows Guardrail badge
    const input = screen.getByLabelText('輸入飲水或小水滴相關問題')
    await user.type(input, '明天推薦買哪支台積電股票？')
    await user.click(screen.getByRole('button', { name: '送出' }))

    expect(await screen.findByText('Guardrail 主題保護已觸發')).toBeInTheDocument()
    expect(screen.getByText(/無法推薦股票喔/)).toBeInTheDocument()
    expect(chatRequests[1].history).toEqual([
      {
        role: 'user',
        content: '依我近 7 天喝水紀錄，哪個時段最需要補水？',
      },
      {
        role: 'assistant',
        content:
          '根據您的近 7 天紀錄，夜間時段補水比例最低，建議睡前 2 小時前先小口補齊。',
      },
    ])

    // 3. Error on chat restores typed text and displays alert
    await user.type(input, '小水滴怎麼防止滿水溢出？')
    await user.click(screen.getByRole('button', { name: '送出' }))
    expect(await screen.findByRole('alert')).toHaveTextContent(
      '無法連線至 Azure OpenAI 服務',
    )
    expect(input).toHaveValue('小水滴怎麼防止滿水溢出？')

    // 4. Retry succeeds and reset button clears back to welcome message
    await user.click(screen.getByRole('button', { name: '送出' }))
    expect(
      await screen.findByText('小水滴透過 YF-S401 流量計即時換算每次出水量。'),
    ).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: '清空對話' }))
    await waitFor(() => {
      expect(
        screen.queryByText('Guardrail 主題保護已觸發'),
      ).not.toBeInTheDocument()
    })
  })
})
