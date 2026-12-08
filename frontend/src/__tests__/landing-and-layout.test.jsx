import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { AppRoutes } from '@/App'

function jsonResponse(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'content-type': 'application/json' },
  })
}

function renderAtRoute(initialEntry = '/') {
  return render(
    <MemoryRouter initialEntries={[initialEntry]}>
      <AppRoutes />
    </MemoryRouter>,
  )
}

describe('Batch 1B Landing Page, SDG Icons, and AppShell Navigation', () => {
  beforeEach(() => {
    vi.spyOn(globalThis, 'fetch').mockImplementation((input) => {
      const url = typeof input === 'string' ? input : input.url
      if (url.endsWith('/api/auth/me')) {
        return Promise.resolve(jsonResponse({ error: 'UNAUTHORIZED', message: '請先登入' }, 401))
      }
      if (url.endsWith('/api/auth/face-status')) {
        return Promise.resolve(jsonResponse({ ready: false }))
      }
      return Promise.resolve(jsonResponse({}))
    })
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('renders Marquee, Navbar, 3-band Landing Page, 4-step workflow, and real SDG icon stickers', async () => {
    renderAtRoute('/')

    expect(screen.getByLabelText('專案特色跑馬燈')).toBeInTheDocument()
    expect(screen.getByRole('navigation', { name: '主導覽列' })).toBeInTheDocument()

    expect(
      screen.getByRole('heading', { level: 1, name: /WATER\s*DROP AIOT/i }),
    ).toBeInTheDocument()
    expect(screen.getByText('為什麼我們打造「小水滴」？')).toBeInTheDocument()

    expect(screen.getByText('STEP 01')).toBeInTheDocument()
    expect(screen.getByText('STEP 02')).toBeInTheDocument()
    expect(screen.getByText('STEP 03')).toBeInTheDocument()
    expect(screen.getByText('STEP 04')).toBeInTheDocument()

    const sdg3Img = screen.getByRole('img', {
      name: 'SDG 3 Good Health and Well-Being 官方圖示',
    })
    const sdg6Img = screen.getByRole('img', {
      name: 'SDG 6 Clean Water and Sanitation 官方圖示',
    })
    const sdg12Img = screen.getByRole('img', {
      name: 'SDG 12 Responsible Consumption and Production 官方圖示',
    })
    expect(sdg3Img).toHaveAttribute('src')
    expect(sdg6Img).toHaveAttribute('src')
    expect(sdg12Img).toHaveAttribute('src')

    expect(await screen.findByText(/蔡瑞陽、陳俊岳、蔡仁懋/)).toBeInTheDocument()
  })

  it('toggles mobile navigation drawer and navigates to LoginPage', async () => {
    const user = userEvent.setup()
    renderAtRoute('/')

    const toggleBtn = screen.getByRole('button', { name: '展開導覽選單' })
    await user.click(toggleBtn)

    const mobileNav = screen.getByRole('navigation', { name: '行動版導覽選單' })
    await user.click(within(mobileNav).getByRole('link', { name: '登入' }))

    expect(await screen.findByRole('heading', { level: 1, name: '組員登入' })).toBeInTheDocument()
    expect(screen.getByText('FACE ID 快速登入')).toBeInTheDocument()
    expect(
      screen.queryByRole('navigation', { name: '行動版導覽選單' }),
    ).not.toBeInTheDocument()
  })

  it('redirects unknown routes back to Landing Page', () => {
    renderAtRoute('/non-existent-page')
    expect(screen.getByText('為什麼我們打造「小水滴」？')).toBeInTheDocument()
  })

  it('displays 登入 button and drives hero pill and ribbon wave CSS vars on scroll only', async () => {
    const rafCallbacks = []
    vi.spyOn(window, 'requestAnimationFrame').mockImplementation((cb) => {
      rafCallbacks.push(cb)
      return rafCallbacks.length
    })
    vi.spyOn(window, 'cancelAnimationFrame').mockImplementation(() => {})

    renderAtRoute('/')

    expect(await screen.findByRole('link', { name: '登入' })).toBeInTheDocument()
    const heroSection = screen
      .getByRole('heading', { level: 1, name: /WATER\s*DROP AIOT/i })
      .closest('section')

    expect(heroSection.style.getPropertyValue('--pill-1-y')).toBe('0.00px')
    expect(heroSection.style.getPropertyValue('--ribbon-x')).toBe('0.00px')

    Object.defineProperty(window, 'scrollY', { value: 180, configurable: true })
    window.dispatchEvent(new Event('scroll'))
    while (rafCallbacks.length > 0) {
      rafCallbacks.shift()(performance.now())
    }

    expect(heroSection.style.getPropertyValue('--pill-1-y')).not.toBe('0.00px')
    expect(heroSection.style.getPropertyValue('--ribbon-x')).not.toBe('0.00px')

    Object.defineProperty(window, 'scrollY', { value: 0, configurable: true })
    window.dispatchEvent(new Event('scroll'))
    while (rafCallbacks.length > 0) {
      rafCallbacks.shift()(performance.now())
    }

    expect(heroSection.style.getPropertyValue('--pill-1-y')).toBe('0.00px')
    expect(heroSection.style.getPropertyValue('--ribbon-x')).toBe('0.00px')
  })
})
