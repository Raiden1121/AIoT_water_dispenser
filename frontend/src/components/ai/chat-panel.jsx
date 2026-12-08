import { useEffect, useRef, useState } from 'react'
import { Bot, RotateCcw, Send, ShieldAlert } from 'lucide-react'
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
import { ApiError, aiApi } from '@/lib/api'

const STARTER_QUESTIONS = [
  '依我近 7 天喝水紀錄，哪個時段最需要補水？',
  '我的每日建議飲水量是如何依體重計算的？',
  '小水滴智慧飲水機如何結合 SDGs 與防溢定量出水？',
  '運動流汗或喝咖啡後，建議怎麼調整喝水？',
]

function createWelcomeMessage(user) {
  const name = user?.display_name || '組員'
  return {
    id: 'welcome',
    role: 'assistant',
    isWelcome: true,
    content: `${name} 您好！我是小水滴 AI 飲水顧問。我可以結合您的身高、體重、每日目標與近 7 天飲水數據回答補水建議，也能介紹小水滴智慧飲水機與 SDGs 設計理念。`,
    guardrailTriggered: false,
    source: 'welcome',
  }
}

export function ChatPanel({ user }) {
  const [messages, setMessages] = useState(() => [createWelcomeMessage(user)])
  const [inputValue, setInputValue] = useState('')
  const [sending, setSending] = useState(false)
  const [error, setError] = useState(null)
  const [suggestedFollowups, setSuggestedFollowups] = useState(STARTER_QUESTIONS)

  const endRef = useRef(null)
  const nextIdRef = useRef(1)

  useEffect(() => {
    endRef.current?.scrollIntoView?.({ behavior: 'smooth', block: 'nearest' })
  }, [messages.length, sending])

  async function sendMessage(rawText) {
    const text = String(rawText ?? '').trim()
    if (!text || sending) {
      return
    }

    const history = messages
      .filter((item) => !item.isWelcome)
      .map((item) => ({ role: item.role, content: item.content }))
      .slice(-10)

    const userMsgId = `user-${nextIdRef.current}`
    nextIdRef.current += 1
    const userMessage = {
      id: userMsgId,
      role: 'user',
      content: text,
    }

    setMessages((prev) => [...prev, userMessage])
    setInputValue('')
    setSending(true)
    setError(null)

    try {
      const res = await aiApi.chat({ message: text, history })
      const assistantMsgId = `assistant-${nextIdRef.current}`
      nextIdRef.current += 1

      const assistantMessage = {
        id: assistantMsgId,
        role: 'assistant',
        content: res.reply,
        guardrailTriggered: Boolean(res.guardrail_triggered),
        guardrailReason: res.guardrail_reason ?? null,
        source: res.source,
        model: res.model,
        fallbackNotice: res.fallback_notice ?? null,
      }

      setMessages((prev) => [...prev, assistantMessage])
      if (Array.isArray(res.suggested_followups) && res.suggested_followups.length > 0) {
        setSuggestedFollowups(res.suggested_followups)
      }
    } catch (err) {
      setMessages((prev) => prev.filter((item) => item.id !== userMsgId))
      setInputValue(text)
      setError(
        err instanceof ApiError
          ? err.message
          : '無法連線至 AI 飲水顧問，請稍後再試',
      )
    } finally {
      setSending(false)
    }
  }

  function handleSubmit(event) {
    event.preventDefault()
    sendMessage(inputValue)
  }

  function handleReset() {
    setMessages([createWelcomeMessage(user)])
    setSuggestedFollowups(STARTER_QUESTIONS)
    setError(null)
  }

  const canReset = messages.length > 1 && !sending

  return (
    <Card surface="white" radius="xl" padding="md" className="flex size-full flex-col justify-between">
      <div>
        <CardHeader className="flex-wrap">
          <div className="flex items-start gap-3">
            <span className="inline-flex size-10 shrink-0 items-center justify-center rounded-full border border-carbon bg-sky-wash">
              <Bot className="size-5 text-carbon" aria-hidden="true" />
            </span>
            <div>
              <CardTitle size="lg">小水滴 AI 顧問聊天室</CardTitle>
              <CardDescription>
                支援多輪追問，並啟用雙層 Guardrail 僅回覆飲水與小水滴議題
              </CardDescription>
            </div>
          </div>

          <Button
            variant="ghost"
            size="sm"
            disabled={!canReset}
            onClick={handleReset}
          >
            <RotateCcw className="size-3.5" aria-hidden="true" />
            清空對話
          </Button>
        </CardHeader>

        <CardContent>
          <div
            role="log"
            aria-live="polite"
            aria-label="AI 飲水顧問對話紀錄"
            className="max-h-96 space-y-3 overflow-y-auto pr-1"
          >
            {messages.map((msg) => {
              if (msg.role === 'user') {
                return (
                  <div key={msg.id} className="ml-auto max-w-xl">
                    <Card surface="sky" radius="md" padding="sm">
                      <div className="space-y-1">
                        <span className="block text-xs font-extrabold text-carbon/70">
                          你
                        </span>
                        <p className="whitespace-pre-line text-sm font-medium leading-relaxed text-carbon">
                          {msg.content}
                        </p>
                      </div>
                    </Card>
                  </div>
                )
              }

              if (msg.guardrailTriggered) {
                return (
                  <div key={msg.id} className="mr-auto max-w-xl">
                    <Card surface="sunburst" radius="md" padding="sm">
                      <div className="space-y-2">
                        <Badge tone="carbon" size="sm">
                          <ShieldAlert className="size-3.5" aria-hidden="true" />
                          Guardrail 主題保護已觸發
                        </Badge>
                        <p className="whitespace-pre-line text-sm font-bold leading-relaxed text-carbon">
                          {msg.content}
                        </p>
                      </div>
                    </Card>
                  </div>
                )
              }

              return (
                <div key={msg.id} className="mr-auto max-w-xl">
                  <Card surface="white" radius="md" padding="sm">
                    <div className="space-y-2">
                      <Badge
                        tone={msg.source === 'fallback_rule' ? 'sunburst' : 'mint'}
                        size="sm"
                      >
                        {msg.source === 'fallback_rule' ? '離線規則回覆' : '小水滴 AI'}
                      </Badge>
                      {msg.fallbackNotice ? (
                        <p className="text-xs font-bold text-carbon/75">
                          {msg.fallbackNotice}
                        </p>
                      ) : null}
                      <p className="whitespace-pre-line text-sm font-medium leading-relaxed text-carbon">
                        {msg.content}
                      </p>
                    </div>
                  </Card>
                </div>
              )
            })}

            {sending ? (
              <div className="mr-auto max-w-xl">
                <Card surface="mist" radius="md" padding="sm">
                  <p role="status" className="text-xs font-bold text-carbon/80">
                    小水滴 AI 思考中...
                  </p>
                </Card>
              </div>
            ) : null}

            <div ref={endRef} />
          </div>
        </CardContent>
      </div>

      <div className="mt-4 space-y-3 border-t border-carbon/15 pt-4">
        <div className="space-y-2">
          <span className="block text-xs font-bold text-carbon/70">快捷提問</span>
          <div className="flex flex-wrap gap-2">
            {suggestedFollowups.map((question) => (
              <Button
                key={question}
                variant="nav"
                size="sm"
                disabled={sending}
                onClick={() => sendMessage(question)}
              >
                {question}
              </Button>
            ))}
          </div>
        </div>

        {error ? (
          <Card surface="lavender" radius="md" padding="sm">
            <p role="alert" className="text-xs font-bold text-ember">
              {error}
            </p>
          </Card>
        ) : null}

        <form
          onSubmit={handleSubmit}
          className="flex flex-col gap-2 sm:flex-row sm:items-start"
        >
          <Input
            aria-label="輸入飲水或小水滴相關問題"
            radius="pill"
            placeholder="問問你的喝水節奏、目標換算，或小水滴智慧飲水機..."
            value={inputValue}
            onChange={(event) => setInputValue(event.target.value)}
            maxLength={1000}
            disabled={sending}
            className="flex-1"
          />
          <Button
            type="submit"
            variant="primary"
            size="md"
            disabled={sending || !inputValue.trim()}
            className="shrink-0"
          >
            <Send className="size-4" aria-hidden="true" />
            {sending ? '回覆中...' : '送出'}
          </Button>
        </form>
      </div>
    </Card>
  )
}
