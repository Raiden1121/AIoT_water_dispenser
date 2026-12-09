/**
 * Thin fetch wrapper for the WaterDrop Node.js backend.
 * - Always sends/receives JSON and keeps the HttpOnly session cookie (same-origin).
 * - Converts network failures and non-2xx responses into ApiError with a readable message.
 */
export class ApiError extends Error {
  constructor(status, code, message) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
  }
}

export async function apiRequest(path, { method = 'GET', body, signal } = {}) {
  const headers = { Accept: 'application/json' }
  const init = { method, headers, credentials: 'same-origin', signal }

  if (body !== undefined) {
    if (body instanceof Blob) {
      headers['Content-Type'] = body.type
      init.body = body
    } else {
      headers['Content-Type'] = 'application/json'
      init.body = JSON.stringify(body)
    }
  }

  let response
  try {
    response = await fetch(path, init)
  } catch (error) {
    if (error?.name === 'AbortError') {
      throw error
    }
    throw new ApiError(
      0,
      'NETWORK_ERROR',
      '無法連線至後端服務，請確認後端（Port 3001）已啟動',
    )
  }

  const contentType = response.headers.get('content-type') ?? ''
  let data = null
  if (contentType.includes('application/json')) {
    try {
      data = await response.json()
    } catch {
      data = null
    }
  }

  if (!response.ok) {
    throw new ApiError(
      response.status,
      data?.error ?? 'HTTP_ERROR',
      data?.message ?? `請求失敗（HTTP ${response.status}）`,
    )
  }

  return data
}

export const authApi = {
  me: () => apiRequest('/api/auth/me'),
  login: (username, password) =>
    apiRequest('/api/auth/login', { method: 'POST', body: { username, password } }),
  logout: () => apiRequest('/api/auth/logout', { method: 'POST' }),
  startFaceScan: () => apiRequest('/api/auth/face-scan/start', { method: 'POST' }),
  uploadFaceFrame: (frame, signal) =>
    apiRequest('/api/auth/face-scan/frame', { method: 'POST', body: frame, signal }),
  cancelFaceScan: () => apiRequest('/api/auth/face-scan/cancel', { method: 'POST' }),
}

export const healthApi = {
  get: () => apiRequest('/api/health'),
}

export const profileApi = {
  update: (patch) => apiRequest('/api/me/profile', { method: 'PATCH', body: patch }),
}

export const statsApi = {
  overview: (days = 7) => apiRequest(`/api/me/stats/overview?days=${days}`),
}

export const waterRecordsApi = {
  list: ({ limit = 10, offset = 0 } = {}) =>
    apiRequest(`/api/me/water-records?limit=${limit}&offset=${offset}`),
}

export const aiApi = {
  analyze: (days = 7) =>
    apiRequest('/api/me/ai/analyze', { method: 'POST', body: { days } }),
  chat: ({ message, history = [] }) =>
    apiRequest('/api/me/ai/chat', { method: 'POST', body: { message, history } }),
}
