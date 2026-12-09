import { useCallback, useEffect, useRef, useState } from 'react'
import { ScanFace } from 'lucide-react'
import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui'
import { ApiError, authApi } from '@/lib/api'

export function FaceCameraLogin({ loginWithFaceFrame }) {
  const videoRef = useRef(null)
  const streamRef = useRef(null)
  const timerRef = useRef(null)
  const abortRef = useRef(null)
  const activeRef = useRef(false)
  const videoWaitsRef = useRef(0)
  const generationRef = useRef(0)
  const startRequestRef = useRef(null)
  const cancelRequestRef = useRef(Promise.resolve())
  const [phase, setPhase] = useState('idle')
  const [error, setError] = useState(null)

  const stopCamera = useCallback((cancel = true) => {
    generationRef.current += 1
    activeRef.current = false
    clearTimeout(timerRef.current)
    abortRef.current?.abort()
    abortRef.current = null
    streamRef.current?.getTracks().forEach((track) => track.stop())
    streamRef.current = null
    if (videoRef.current) videoRef.current.srcObject = null
    if (cancel) {
      const pendingStart = startRequestRef.current
      const pendingCancel = cancelRequestRef.current
      cancelRequestRef.current = Promise.allSettled([pendingStart, pendingCancel])
        .then(() => authApi.cancelFaceScan())
        .catch(() => {})
    }
  }, [])

  useEffect(() => () => stopCamera(), [stopCamera])

  async function scanFrame(generation) {
    if (!activeRef.current || generation !== generationRef.current) return
    const video = videoRef.current
    if (!video) return
    try {
      if (!video.videoWidth || !video.videoHeight) {
        videoWaitsRef.current += 1
        if (videoWaitsRef.current > 20) throw new Error('camera-not-ready')
        timerRef.current = setTimeout(() => scanFrame(generation), 250)
        return
      }
      const canvas = document.createElement('canvas')
      const width = Math.min(video.videoWidth, 640)
      const height = Math.round(width * (video.videoHeight / video.videoWidth))
      canvas.width = width
      canvas.height = height
      canvas.getContext('2d').drawImage(video, 0, 0, width, height)
      const frame = await new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.75))
      if (!frame || !activeRef.current || generation !== generationRef.current) return
      abortRef.current = new AbortController()
      const result = await loginWithFaceFrame(frame, abortRef.current.signal)
      abortRef.current = null
      if (!activeRef.current || generation !== generationRef.current) return
      if (result.status === 'authenticated') {
        stopCamera(false)
        return
      }
      timerRef.current = setTimeout(() => scanFrame(generation), 1000)
    } catch (caught) {
      if (!activeRef.current || generation !== generationRef.current) return
      stopCamera()
      setPhase('idle')
      setError(caught instanceof ApiError ? caught.message : caught?.message === 'camera-not-ready' ? '鏡頭沒有提供畫面，請重試或改用帳密登入' : '無法辨識影像，請重試或改用帳密登入')
    }
  }

  async function startCamera() {
    setError(null)
    if (window.isSecureContext === false || !navigator.mediaDevices?.getUserMedia) {
      setError('此網址無法使用鏡頭，請改用樹莓派的 HTTPS 網址')
      return
    }
    activeRef.current = true
    const generation = ++generationRef.current
    videoWaitsRef.current = 0
    setPhase('opening')
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: 'user' }, audio: false,
      })
      if (!activeRef.current || generation !== generationRef.current) {
        stream.getTracks().forEach((track) => track.stop())
        return
      }
      streamRef.current = stream
      if (videoRef.current) videoRef.current.srcObject = stream
      await cancelRequestRef.current
      if (!activeRef.current || generation !== generationRef.current) return
      const startRequest = authApi.startFaceScan()
      startRequestRef.current = startRequest
      try {
        await startRequest
      } finally {
        if (startRequestRef.current === startRequest) startRequestRef.current = null
      }
      if (!activeRef.current || generation !== generationRef.current) return
      setPhase('scanning')
      timerRef.current = setTimeout(() => scanFrame(generation), 300)
    } catch (caught) {
      if (generation !== generationRef.current) return
      stopCamera()
      setPhase('idle')
      setError(caught instanceof ApiError ? caught.message : '無法開啟鏡頭，請確認瀏覽器權限')
    }
  }

  return (
    <Card surface="violet" radius="xl" padding="md">
      <CardHeader>
        <Badge tone="mint" shape="sticker" tilt="left">
          <ScanFace className="size-3.5" aria-hidden="true" />
          FACE ID 快速登入
        </Badge>
      </CardHeader>
      <CardContent>
        <CardTitle size="lg">使用手機或電腦鏡頭登入</CardTitle>
        <CardDescription>開啟前鏡頭，對準一張人臉；辨識成功後會直接登入你的帳號。</CardDescription>
        <video ref={videoRef} autoPlay playsInline muted className={phase === 'idle' ? 'hidden' : 'mt-4 w-full rounded-xl bg-black'} aria-label="臉部辨識鏡頭預覽" />
        {phase === 'scanning' && <p className="mt-3 text-sm font-semibold" role="status">正在辨識，請保持臉部清楚且畫面中只有一人…</p>}
        <div className="mt-4">
          {phase === 'idle' ? (
            <Button variant="secondary" size="lg" className="w-full" onClick={startCamera}>開啟鏡頭辨識登入</Button>
          ) : (
            <Button variant="secondary" size="lg" className="w-full" onClick={() => { stopCamera(); setPhase('idle') }}>
              {phase === 'opening' ? '取消開啟鏡頭' : '停止辨識'}
            </Button>
          )}
        </div>
        {error && <p role="alert" className="mt-3 text-sm font-bold text-ember">{error}</p>}
        <p className="mt-3 text-xs">展示用便利登入；照片可能冒用。請在可信任的網路使用。</p>
      </CardContent>
    </Card>
  )
}
