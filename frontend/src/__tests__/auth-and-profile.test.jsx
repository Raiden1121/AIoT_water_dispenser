import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { AppRoutes } from '@/App'

function jsonResponse(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'content-type': 'application/json' },
  })
}

function createMemberUser(overrides = {}) {
  return {
    id: 1,
    username: 'rytsai',
    display_name: '蔡瑞陽',
    face_person_id: 1,
    height_cm: 174,
    weight_kg: 68,
    daily_goal_ml: null,
    effective_daily_goal_ml: 2244,
    goal_source: 'weight_formula',
    ...overrides,
  }
}

function emptyOverview(goalMl = 2244) {
  return {
    timezone: 'Asia/Taipei',
    window_days: 7,
    today: {
      date: '2026-12-08',
      total_ml: 0,
      count: 0,
      goal_ml: goalMl,
      completion_pct: 0,
      remaining_ml: goalMl,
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
  }
}

function mockBackendRoutes(handlers = {}) {
  return vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init = {}) => {
    const url = typeof input === 'string' ? input : input.url
    const method = (init.method ?? 'GET').toUpperCase()
    const body = typeof init.body === 'string' ? JSON.parse(init.body) : init.body

    if (url.endsWith('/api/auth/me') && method === 'GET') {
      if (handlers.me) {
        return handlers.me()
      }
      return jsonResponse({ error: 'UNAUTHORIZED', message: '請先登入組員帳號' }, 401)
    }

    if (url.endsWith('/api/auth/login') && method === 'POST') {
      if (handlers.login) {
        return handlers.login(body)
      }
    }

    if (url.endsWith('/api/auth/logout') && method === 'POST') {
      if (handlers.logout) {
        return handlers.logout()
      }
      return jsonResponse({ ok: true })
    }

    if (url.endsWith('/api/auth/face-scan/start') && method === 'POST') {
      return handlers.faceScanStart?.() ?? jsonResponse({ expires_in_seconds: 30 })
    }
    if (url.endsWith('/api/auth/face-scan/frame') && method === 'POST') {
      return handlers.faceScanFrame?.(body) ?? jsonResponse({ status: 'scanning' })
    }
    if (url.endsWith('/api/auth/face-scan/cancel') && method === 'POST') {
      return handlers.faceScanCancel?.() ?? jsonResponse({ ok: true })
    }

    if (url.endsWith('/api/me/profile') && method === 'PATCH') {
      if (handlers.patchProfile) {
        return handlers.patchProfile(body)
      }
    }

    if (url.includes('/api/me/stats/overview') && method === 'GET') {
      if (handlers.overview) {
        return handlers.overview()
      }
      return jsonResponse(emptyOverview())
    }

    if (url.includes('/api/me/water-records') && method === 'GET') {
      if (handlers.waterRecords) {
        return handlers.waterRecords(url)
      }
      return jsonResponse({ items: [], total: 0, limit: 8, offset: 0, has_more: false })
    }

    return jsonResponse({ error: 'NOT_FOUND', message: `Unhandled ${method} ${url}` }, 404)
  })
}

function renderRoutes(initialEntry = '/') {
  return render(
    <MemoryRouter initialEntries={[initialEntry]}>
      <AppRoutes />
    </MemoryRouter>,
  )
}

describe('Batch 3A Auth, Face Login, Protected Routes, and Profile Modal', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('redirects unauthenticated visits to /dashboard and /ai to /login', async () => {
    mockBackendRoutes()
    const { unmount } = renderRoutes('/dashboard')

    expect(await screen.findByText('MEMBER LOGIN')).toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 1, name: '組員登入' })).toBeInTheDocument()
    unmount()

    renderRoutes('/ai')
    expect(await screen.findByText('MEMBER LOGIN')).toBeInTheDocument()
  })

  it('validates login form, surfaces 401 error, and logs in via demo quick-fill', async () => {
    const user = userEvent.setup()
    const rytsai = createMemberUser()

    const loginSpy = vi.fn((body) => {
      if (body.password !== 'waterdrop123') {
        return jsonResponse({ error: 'INVALID_CREDENTIALS', message: '帳號或密碼錯誤' }, 401)
      }
      return jsonResponse({ user: rytsai })
    })

    mockBackendRoutes({ login: loginSpy })
    renderRoutes('/login')

    await screen.findByRole('heading', { level: 1, name: '組員登入' })

    // 1. Blank form validation
    await user.click(screen.getByRole('button', { name: '登入' }))
    expect(screen.getByRole('alert')).toHaveTextContent('請輸入帳號與密碼')
    expect(loginSpy).not.toHaveBeenCalled()

    // 2. Wrong password returns 401 error message
    await user.type(screen.getByLabelText('帳號'), 'rytsai')
    await user.type(screen.getByLabelText('密碼'), 'wrongpass')
    await user.click(screen.getByRole('button', { name: '登入' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('帳號或密碼錯誤')

    // 3. Showcase demo quick-fill fills demo / waterdrop123; then member quick-fill + submit redirects to Dashboard
    await user.click(
      screen.getByRole('button', { name: '展示範例帳號 · demo（內建 7 天示範數據）' }),
    )
    expect(screen.getByLabelText('帳號')).toHaveValue('demo')
    expect(screen.getByLabelText('密碼')).toHaveValue('waterdrop123')

    await user.click(screen.getByRole('button', { name: /蔡瑞陽 · rytsai/ }))
    await user.click(screen.getByRole('button', { name: '登入' }))

    expect(
      await screen.findByRole('heading', { level: 1, name: '歡迎回來，蔡瑞陽' }),
    ).toBeInTheDocument()
    expect(screen.getByText('174 cm')).toBeInTheDocument()
    expect(screen.getByText('68 kg')).toBeInTheDocument()
    expect(screen.getByText('2,244 mL')).toBeInTheDocument()

    // Navbar updates to show logged-in display name and logout button
    expect(screen.getByRole('button', { name: '登出' })).toBeInTheDocument()
    expect(screen.getByText('蔡瑞陽')).toBeInTheDocument()
  })

  it('opens the front camera, sends a JPEG, and logs in the matching account', async () => {
    const user = userEvent.setup()
    const stop = vi.fn()
    const getUserMedia = vi.fn(async () => ({ getTracks: () => [{ stop }] }))
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true, value: { getUserMedia },
    })
    vi.spyOn(HTMLVideoElement.prototype, 'videoWidth', 'get').mockReturnValue(640)
    vi.spyOn(HTMLVideoElement.prototype, 'videoHeight', 'get').mockReturnValue(480)
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({ drawImage: vi.fn() })
    vi.spyOn(HTMLCanvasElement.prototype, 'toBlob').mockImplementation((callback) => {
      callback(new Blob(['jpeg'], { type: 'image/jpeg' }))
    })
    const chris = createMemberUser({
      id: 2, username: 'cychen', display_name: '陳俊岳', face_person_id: 7,
      height_cm: 176, weight_kg: 72, effective_daily_goal_ml: 2376,
    })
    const frameSpy = vi.fn(() => jsonResponse({ status: 'authenticated', user: chris }))
    mockBackendRoutes({ faceScanFrame: frameSpy })
    renderRoutes('/login')
    await user.click(screen.getByRole('button', { name: '開啟鏡頭辨識登入' }))
    expect(getUserMedia).toHaveBeenCalledWith({ video: { facingMode: 'user' }, audio: false })
    expect(await screen.findByRole('heading', { level: 1, name: '歡迎回來，陳俊岳' })).toBeInTheDocument()
    expect(frameSpy).toHaveBeenCalled()
    expect(stop).toHaveBeenCalled()
  })

  it('waits for camera video dimensions before capturing a frame', async () => {
    const user = userEvent.setup()
    let ready = false
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: { getUserMedia: vi.fn(async () => ({ getTracks: () => [{ stop: vi.fn() }] })) },
    })
    vi.spyOn(HTMLVideoElement.prototype, 'videoWidth', 'get').mockImplementation(() => ready ? 640 : 0)
    vi.spyOn(HTMLVideoElement.prototype, 'videoHeight', 'get').mockImplementation(() => ready ? 480 : 0)
    const drawImage = vi.fn()
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({ drawImage })
    vi.spyOn(HTMLCanvasElement.prototype, 'toBlob').mockImplementation((callback) => {
      callback(new Blob(['jpeg'], { type: 'image/jpeg' }))
    })
    const frameSpy = vi.fn(() => jsonResponse({ status: 'authenticated', user: createMemberUser() }))
    mockBackendRoutes({ faceScanFrame: frameSpy })
    renderRoutes('/login')

    await user.click(screen.getByRole('button', { name: '開啟鏡頭辨識登入' }))
    await screen.findByText(/正在辨識/)
    await new Promise((resolve) => setTimeout(resolve, 350))
    expect(drawImage).not.toHaveBeenCalled()
    expect(frameSpy).not.toHaveBeenCalled()
    ready = true
    expect(await screen.findByRole('heading', { level: 1, name: '歡迎回來，蔡瑞陽' })).toBeInTheDocument()
    expect(drawImage).toHaveBeenCalledOnce()
  })

  it('stops a stale camera stream when cancel is followed by a new scan', async () => {
    const user = userEvent.setup()
    let resolveFirstCamera
    const firstStop = vi.fn()
    const secondStop = vi.fn()
    const getUserMedia = vi.fn()
      .mockImplementationOnce(() => new Promise((resolve) => { resolveFirstCamera = resolve }))
      .mockResolvedValueOnce({ getTracks: () => [{ stop: secondStop }] })
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true, value: { getUserMedia },
    })
    mockBackendRoutes()
    renderRoutes('/login')

    await user.click(screen.getByRole('button', { name: '開啟鏡頭辨識登入' }))
    await user.click(screen.getByRole('button', { name: '取消開啟鏡頭' }))
    await user.click(screen.getByRole('button', { name: '開啟鏡頭辨識登入' }))
    await screen.findByRole('button', { name: '停止辨識' })
    resolveFirstCamera({ getTracks: () => [{ stop: firstStop }] })
    await waitFor(() => expect(firstStop).toHaveBeenCalledOnce())
    expect(secondStop).not.toHaveBeenCalled()
    await user.click(screen.getByRole('button', { name: '停止辨識' }))
    expect(secondStop).toHaveBeenCalledOnce()
  })

  it('waits for an old scan start and its cancellation before starting again', async () => {
    const user = userEvent.setup()
    let resolveFirstStart
    let resolveCancel
    const firstStart = new Promise((resolve) => { resolveFirstStart = resolve })
    const cancel = new Promise((resolve) => { resolveCancel = resolve })
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: { getUserMedia: vi.fn(async () => ({ getTracks: () => [{ stop: vi.fn() }] })) },
    })
    const startSpy = vi.fn()
      .mockImplementationOnce(() => firstStart)
      .mockImplementationOnce(() => jsonResponse({ expires_in_seconds: 30 }))
    const cancelSpy = vi.fn(() => cancel)
    mockBackendRoutes({ faceScanStart: startSpy, faceScanCancel: cancelSpy })
    renderRoutes('/login')

    await user.click(screen.getByRole('button', { name: '開啟鏡頭辨識登入' }))
    await waitFor(() => expect(startSpy).toHaveBeenCalledOnce())
    await user.click(screen.getByRole('button', { name: '取消開啟鏡頭' }))
    await user.click(screen.getByRole('button', { name: '開啟鏡頭辨識登入' }))
    expect(startSpy).toHaveBeenCalledOnce()
    resolveFirstStart(jsonResponse({ expires_in_seconds: 30 }))
    await waitFor(() => expect(cancelSpy).toHaveBeenCalledOnce())
    expect(startSpy).toHaveBeenCalledOnce()
    resolveCancel(jsonResponse({ ok: true }))
    await waitFor(() => expect(startSpy).toHaveBeenCalledTimes(2))
  })

  it('stops the camera when the user cancels and explains missing HTTPS', async () => {
    const user = userEvent.setup()
    const stop = vi.fn()
    const getUserMedia = vi.fn(async () => ({ getTracks: () => [{ stop }] }))
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true, value: { getUserMedia },
    })
    mockBackendRoutes()
    const { unmount } = renderRoutes('/login')
    await user.click(screen.getByRole('button', { name: '開啟鏡頭辨識登入' }))
    await user.click(await screen.findByRole('button', { name: '停止辨識' }))
    expect(stop).toHaveBeenCalledTimes(1)
    unmount()
    Object.defineProperty(window, 'isSecureContext', { configurable: true, value: false })
    renderRoutes('/login')
    await user.click(screen.getByRole('button', { name: '開啟鏡頭辨識登入' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('HTTPS')
    Object.defineProperty(window, 'isSecureContext', { configurable: true, value: true })
  })

  it('validates and updates personal body metrics and custom/auto daily goal in ProfileModal', async () => {
    const user = userEvent.setup()
    let currentUser = createMemberUser()

    const patchProfileSpy = vi.fn((body) => {
      const nextWeight = body.weight_kg
      const nextCustomGoal = body.daily_goal_ml
      currentUser = createMemberUser({
        height_cm: body.height_cm,
        weight_kg: nextWeight,
        daily_goal_ml: nextCustomGoal,
        effective_daily_goal_ml: nextCustomGoal ?? Math.round(nextWeight * 33),
        goal_source: nextCustomGoal ? 'custom' : 'weight_formula',
      })
      return jsonResponse({ user: currentUser })
    })

    mockBackendRoutes({
      me: () => jsonResponse({ user: currentUser }),
      patchProfile: patchProfileSpy,
    })

    renderRoutes('/dashboard')
    expect(
      await screen.findByRole('heading', { level: 1, name: '歡迎回來，蔡瑞陽' }),
    ).toBeInTheDocument()

    // Open ProfileModal
    await user.click(screen.getByRole('button', { name: '編輯身體數值' }))
    const dialog = screen.getByRole('dialog', { name: '編輯個人身體數值' })

    // Invalid height blocks submission without calling PATCH
    const heightInput = within(dialog).getByLabelText('身高')
    const weightInput = within(dialog).getByLabelText('體重')

    await user.clear(heightInput)
    await user.type(heightInput, '50')
    await user.click(within(dialog).getByRole('button', { name: '儲存設定' }))
    expect(within(dialog).getByRole('alert')).toHaveTextContent('身高需介於 80–250 cm')
    expect(patchProfileSpy).not.toHaveBeenCalled()

    // Enter valid height/weight and verify live preview updates to 2,310 mL
    await user.clear(heightInput)
    await user.type(heightInput, '175.5')
    await user.clear(weightInput)
    await user.type(weightInput, '70')
    expect(within(dialog).getByText('2,310 mL')).toBeInTheDocument()

    await user.click(within(dialog).getByRole('button', { name: '儲存設定' }))
    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })

    expect(patchProfileSpy).toHaveBeenCalledWith({
      height_cm: 175.5,
      weight_kg: 70,
      daily_goal_ml: null,
    })
    expect(screen.getByRole('status')).toHaveTextContent('個人身體數值與每日飲水目標已更新！')
    expect(screen.getByText('175.5 cm')).toBeInTheDocument()
    expect(screen.getByText('70 kg')).toBeInTheDocument()
    expect(screen.getByText('2,310 mL')).toBeInTheDocument()

    // Re-open to set custom goal 2600, then reset back to weight formula
    await user.click(screen.getByRole('button', { name: '編輯身體數值' }))
    const dialog2 = screen.getByRole('dialog', { name: '編輯個人身體數值' })
    const goalInput2 = within(dialog2).getByLabelText('自訂每日目標（選填）')
    await user.type(goalInput2, '2600')
    expect(within(dialog2).getByText('2,600 mL')).toBeInTheDocument()
    expect(within(dialog2).getByText('自訂目標')).toBeInTheDocument()

    await user.click(within(dialog2).getByRole('button', { name: '儲存設定' }))
    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })
    expect(screen.getByText('2,600 mL')).toBeInTheDocument()

    // Re-open and click 恢復依體重自動換算
    await user.click(screen.getByRole('button', { name: '編輯身體數值' }))
    const dialog3 = screen.getByRole('dialog', { name: '編輯個人身體數值' })
    await user.click(within(dialog3).getByRole('button', { name: '恢復依體重自動換算' }))
    expect(within(dialog3).getByText('2,310 mL')).toBeInTheDocument()
    await user.click(within(dialog3).getByRole('button', { name: '儲存設定' }))

    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })
    expect(screen.getByText('2,310 mL')).toBeInTheDocument()
  })

  it('logs out via Navbar, redirects to Landing Page, and locks /dashboard again', async () => {
    const user = userEvent.setup()
    let authenticated = true
    const logoutSpy = vi.fn(() => {
      authenticated = false
      return jsonResponse({ ok: true })
    })

    mockBackendRoutes({
      me: () =>
        authenticated
          ? jsonResponse({ user: createMemberUser() })
          : jsonResponse({ error: 'UNAUTHORIZED' }, 401),
      logout: logoutSpy,
    })

    renderRoutes('/dashboard')
    expect(
      await screen.findByRole('heading', { level: 1, name: '歡迎回來，蔡瑞陽' }),
    ).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: '登出' }))
    expect(logoutSpy).toHaveBeenCalledTimes(1)

    expect(await screen.findByText('為什麼我們打造「小水滴」？')).toBeInTheDocument()
    expect(await screen.findByRole('link', { name: '登入' })).toBeInTheDocument()

    // Trying to visit /dashboard after logout redirects to /login
    await user.click(screen.getByRole('link', { name: '飲水儀表板' }))
    expect(await screen.findByRole('heading', { level: 1, name: '組員登入' })).toBeInTheDocument()
  })
})
