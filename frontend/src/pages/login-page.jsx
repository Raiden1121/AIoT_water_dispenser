import { useEffect, useState } from 'react'
import { KeyRound, LogIn, ScanFace, UsersRound } from 'lucide-react'
import { Navigate, useLocation } from 'react-router-dom'
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  Input,
} from '@/components/ui'
import { ApiError, authApi } from '@/lib/api'
import { useAuth } from '@/lib/use-auth'

const FACE_POLL_INTERVAL_MS = 2000
const DEMO_PASSWORD = 'waterdrop123'
const SHOW_TEAM_QUICKFILL =
  import.meta.env.DEV || import.meta.env.VITE_SHOW_DEMO_ACCOUNTS === 'true'

const DEMO_SHOWCASE_ACCOUNT = { username: 'demo', name: '展示範例帳號' }

const TEAM_ACCOUNTS = [
  { username: 'rytsai', name: '蔡瑞陽' },
  { username: 'cychen', name: '陳俊岳' },
  { username: 'jmtsai', name: '蔡仁懋' },
]

function FaceLoginCard({ face, error, submitting, onLogin }) {
  const ready = face.phase === 'ready' && face.data
  const offline = face.phase === 'offline'

  return (
    <Card surface={ready ? 'violet' : 'white'} radius="xl" padding="md" aria-live="polite">
      <CardHeader>
        <Badge tone={ready ? 'mint' : 'lavender'} shape="sticker" tilt="left">
          <ScanFace className="size-3.5" aria-hidden="true" />
          FACE ID 快速登入
        </Badge>
        <Badge tone={ready ? 'white' : offline ? 'ember' : 'mist'} size="sm">
          {ready ? `${face.data.remaining_seconds} 秒` : offline ? 'OFFLINE' : '偵測中'}
        </Badge>
      </CardHeader>

      {ready ? (
        <CardContent>
          <CardTitle size="lg">偵測到：{face.data.display_name}</CardTitle>
          <CardDescription>
            飲水機剛完成人臉辨識，請確認是本人後於倒數結束前一鍵登入。
          </CardDescription>
          <Button
            variant="secondary"
            size="lg"
            className="w-full"
            disabled={submitting}
            onClick={onLogin}
          >
            {submitting ? '登入中...' : `以 ${face.data.display_name} 身分一鍵登入`}
          </Button>
        </CardContent>
      ) : (
        <CardContent>
          <CardTitle>{offline ? '暫時無法偵測飲水機' : '等待飲水機人臉辨識'}</CardTitle>
          <CardDescription>
            {offline
              ? '目前連不到後端服務，請確認後端已啟動，或改用左側帳號密碼登入。'
              : '站到小水滴飲水機前完成人臉辨識後，筆電或同區網手機瀏覽器會在 2 秒內自動顯示一鍵登入按鈕（60 秒內有效）。'}
          </CardDescription>
        </CardContent>
      )}

      {error ? (
        <p role="alert" className="mt-4 text-sm font-bold">
          {error}
        </p>
      ) : null}
    </Card>
  )
}

export function LoginPage() {
  const { status, login, loginWithFace } = useAuth()
  const location = useLocation()
  const redirectTo = location.state?.from?.pathname ?? '/dashboard'

  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [formError, setFormError] = useState(null)
  const [submitting, setSubmitting] = useState(false)

  const [face, setFace] = useState({ phase: 'checking', data: null })
  const [faceError, setFaceError] = useState(null)
  const [faceSubmitting, setFaceSubmitting] = useState(false)

  useEffect(() => {
    let active = true

    function pollFaceStatus() {
      authApi
        .faceStatus()
        .then((data) => {
          if (active) {
            setFace({ phase: data?.ready ? 'ready' : 'idle', data })
          }
        })
        .catch(() => {
          if (active) {
            setFace({ phase: 'offline', data: null })
          }
        })
    }

    pollFaceStatus()
    const timer = setInterval(pollFaceStatus, FACE_POLL_INTERVAL_MS)
    return () => {
      active = false
      clearInterval(timer)
    }
  }, [])

  if (status === 'authenticated') {
    return <Navigate to={redirectTo} replace />
  }

  async function handleSubmit(event) {
    event.preventDefault()
    if (!username.trim() || !password) {
      setFormError('請輸入帳號與密碼')
      return
    }
    setSubmitting(true)
    setFormError(null)
    try {
      await login(username.trim(), password)
    } catch (error) {
      setFormError(error instanceof ApiError ? error.message : '登入失敗，請稍後再試')
      setSubmitting(false)
    }
  }

  async function handleFaceLogin() {
    if (!face.data?.handoff_id) {
      return
    }
    setFaceSubmitting(true)
    setFaceError(null)
    try {
      await loginWithFace(face.data.handoff_id)
    } catch (error) {
      setFaceError(error instanceof ApiError ? error.message : '臉部辨識登入失敗，請重新辨識')
      setFace({ phase: 'idle', data: null })
      setFaceSubmitting(false)
    }
  }

  function fillDemoAccount(account) {
    setUsername(account.username)
    setPassword(DEMO_PASSWORD)
    setFormError(null)
  }

  return (
    <main className="bg-sky-wash py-10 sm:py-16">
      <div className="mx-auto grid max-w-6xl gap-6 px-4 sm:px-6 lg:grid-cols-5">
        <Card surface="white" radius="xl" padding="lg" className="lg:col-span-3">
          <div className="space-y-3">
            <Badge tone="blue" shape="sticker" tilt="left">
              <KeyRound className="size-3.5" aria-hidden="true" />
              MEMBER LOGIN
            </Badge>
            <h1 className="text-3xl font-extrabold tracking-tight sm:text-4xl">組員登入</h1>
            <p className="text-sm font-medium leading-relaxed text-carbon/80">
              登入後即可查看你的個人飲水紀錄、每日目標達成率與 AI 補水建議；每位組員只看得到自己的資料。
            </p>
          </div>

          <form className="mt-8 space-y-5" onSubmit={handleSubmit} noValidate>
            <Input
              label="帳號"
              name="username"
              autoComplete="username"
              placeholder="例如 rytsai"
              value={username}
              onChange={(event) => setUsername(event.target.value)}
            />
            <Input
              label="密碼"
              name="password"
              type="password"
              autoComplete="current-password"
              placeholder="請輸入密碼"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />

            {formError ? (
              <p role="alert" className="text-sm font-bold text-ember">
                {formError}
              </p>
            ) : null}

            <Button type="submit" variant="primary" size="lg" className="w-full" disabled={submitting}>
              <LogIn className="size-4" aria-hidden="true" />
              {submitting ? '登入中...' : '登入'}
            </Button>
          </form>
        </Card>

        <div
          className={
            face.phase === 'ready'
              ? 'order-first flex flex-col gap-6 lg:order-none lg:col-span-2'
              : 'flex flex-col gap-6 lg:col-span-2'
          }
        >
          <FaceLoginCard
            face={face}
            error={faceError}
            submitting={faceSubmitting}
            onLogin={handleFaceLogin}
          />

          <Card surface="lavender" radius="xl" padding="md">
            <CardHeader>
              <div>
                <CardTitle>展示體驗帳號快填</CardTitle>
                <CardDescription>
                  展示用帳號 demo / {DEMO_PASSWORD}，內建 7 天示範飲水圖表與 AI 顧問體驗。
                </CardDescription>
              </div>
              <Badge tone="carbon" size="sm">
                <UsersRound className="size-3" aria-hidden="true" />
                DEMO
              </Badge>
            </CardHeader>
            <div className="space-y-3">
              <Button
                variant="primary"
                size="sm"
                className="w-full"
                onClick={() => fillDemoAccount(DEMO_SHOWCASE_ACCOUNT)}
              >
                {DEMO_SHOWCASE_ACCOUNT.name} · {DEMO_SHOWCASE_ACCOUNT.username}（內建 7 天示範數據）
              </Button>
              {SHOW_TEAM_QUICKFILL ? (
                <div className="space-y-2 border-t border-carbon/15 pt-3">
                  <span className="block text-xs font-bold text-carbon/70">
                    開發模式：三位組員實測帳號快填
                  </span>
                  <div className="flex flex-wrap gap-2">
                    {TEAM_ACCOUNTS.map((account) => (
                      <Button
                        key={account.username}
                        variant="secondary"
                        size="sm"
                        onClick={() => fillDemoAccount(account)}
                      >
                        {account.name} · {account.username}
                      </Button>
                    ))}
                  </div>
                </div>
              ) : null}
            </div>
          </Card>
        </div>
      </div>
    </main>
  )
}
