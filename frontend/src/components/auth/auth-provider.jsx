import { useCallback, useEffect, useMemo, useState } from 'react'
import { ApiError, authApi, profileApi } from '@/lib/api'
import { AuthContext } from '@/lib/auth-context'

const ANONYMOUS_SESSION = { status: 'anonymous', user: null }

/**
 * Global login state. On mount it asks the backend who is logged in
 * (the session itself lives in an HttpOnly cookie the browser keeps for us).
 */
export function AuthProvider({ children }) {
  const [session, setSession] = useState({ status: 'loading', user: null })

  useEffect(() => {
    let active = true
    authApi
      .me()
      .then((data) => {
        if (active) {
          setSession({ status: 'authenticated', user: data.user })
        }
      })
      .catch(() => {
        if (active) {
          setSession(ANONYMOUS_SESSION)
        }
      })
    return () => {
      active = false
    }
  }, [])

  const login = useCallback(async (username, password) => {
    const data = await authApi.login(username, password)
    setSession({ status: 'authenticated', user: data.user })
    return data.user
  }, [])

  const loginWithFaceFrame = useCallback(async (frame, signal) => {
    const data = await authApi.uploadFaceFrame(frame, signal)
    if (data.status === 'authenticated') {
      setSession({ status: 'authenticated', user: data.user })
    }
    return data
  }, [])

  const logout = useCallback(async () => {
    try {
      await authApi.logout()
    } catch {
      // Clear local state even if the backend is unreachable.
    } finally {
      setSession(ANONYMOUS_SESSION)
    }
  }, [])

  const updateProfile = useCallback(async (patch) => {
    try {
      const data = await profileApi.update(patch)
      setSession((prev) => ({ ...prev, user: data.user }))
      return data.user
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        setSession(ANONYMOUS_SESSION)
      }
      throw error
    }
  }, [])

  const value = useMemo(
    () => ({
      status: session.status,
      user: session.user,
      isAuthenticated: session.status === 'authenticated',
      login,
      loginWithFaceFrame,
      logout,
      updateProfile,
    }),
    [session, login, loginWithFaceFrame, logout, updateProfile],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
