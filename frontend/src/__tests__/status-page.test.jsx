import { render, screen, waitFor } from '@testing-library/react'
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

describe('StatusPage (/status API Health Check)', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('displays HEALTHY status, SQLite readiness, and Azure configuration when backend responds ok', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation((input) => {
      const url = typeof input === 'string' ? input : input.url
      if (url.endsWith('/api/auth/me')) {
        return Promise.resolve(jsonResponse({ error: 'UNAUTHORIZED' }, 401))
      }
      if (url.endsWith('/api/health')) {
        return Promise.resolve(
          jsonResponse({
            status: 'ok',
            database: 'connected',
            azure_openai_configured: true,
            device_token_configured: true,
          }),
        )
      }
      return Promise.resolve(jsonResponse({}))
    })

    render(
      <MemoryRouter initialEntries={['/status']}>
        <AppRoutes />
      </MemoryRouter>,
    )

    await waitFor(() => {
      expect(screen.getByText('HEALTHY')).toBeInTheDocument()
    })

    expect(screen.getByText('後端 API 連線正常（Online）')).toBeInTheDocument()
    expect(screen.getByText('已連線就緒')).toBeInTheDocument()
    expect(screen.getByText('環境變數已設定')).toBeInTheDocument()
    expect(screen.getByText('已啟用保護')).toBeInTheDocument()
  })

  it('handles offline backend gracefully and recovers on clicking retry button', async () => {
    const user = userEvent.setup()
    let healthCallCount = 0

    vi.spyOn(globalThis, 'fetch').mockImplementation((input) => {
      const url = typeof input === 'string' ? input : input.url
      if (url.endsWith('/api/auth/me')) {
        return Promise.resolve(jsonResponse({ error: 'UNAUTHORIZED' }, 401))
      }
      if (url.endsWith('/api/health')) {
        healthCallCount += 1
        if (healthCallCount === 1) {
          return Promise.reject(new TypeError('Failed to fetch'))
        }
        return Promise.resolve(
          jsonResponse({
            status: 'ok',
            database: 'connected',
            azure_openai_configured: false,
            device_token_configured: true,
          }),
        )
      }
      return Promise.resolve(jsonResponse({}))
    })

    render(
      <MemoryRouter initialEntries={['/status']}>
        <AppRoutes />
      </MemoryRouter>,
    )

    await waitFor(() => {
      expect(screen.getByText('OFFLINE')).toBeInTheDocument()
    })
    expect(screen.getByText('後端 API 目前尚未連線（Offline）')).toBeInTheDocument()
    expect(screen.getByText(/Failed to fetch/)).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: '重新檢查連線' }))

    await waitFor(() => {
      expect(screen.getByText('HEALTHY')).toBeInTheDocument()
    })
    expect(screen.getByText('尚未設定金鑰')).toBeInTheDocument()
    expect(healthCallCount).toBe(2)
  })
})
