import { Router } from 'express'
import { AiServiceError } from '../services/azure-openai-service.js'
import { getUserOverviewStats } from '../services/stats-service.js'

const MAX_CHAT_HISTORY_ITEMS = 10
const MAX_CHAT_MESSAGE_LENGTH = 1000
const MAX_HISTORY_CONTENT_LENGTH = 2000

function validateChatHistory(rawHistory) {
  if (rawHistory === undefined) {
    return { valid: true, items: [] }
  }

  if (!Array.isArray(rawHistory)) {
    return {
      valid: false,
      message: 'history 必須為訊息陣列',
    }
  }

  const normalized = []
  for (const entry of rawHistory) {
    if (!entry || typeof entry !== 'object' || Array.isArray(entry)) {
      return {
        valid: false,
        message: 'history 內的每一筆訊息都必須為物件',
      }
    }

    if (entry.role !== 'user' && entry.role !== 'assistant') {
      return {
        valid: false,
        message: 'history 訊息 role 僅允許 user 或 assistant',
      }
    }

    if (typeof entry.content !== 'string') {
      return {
        valid: false,
        message: 'history 訊息 content 必須為字串',
      }
    }

    const content = entry.content.trim()
    if (!content || content.length > MAX_HISTORY_CONTENT_LENGTH) {
      return {
        valid: false,
        message: `history 訊息 content 長度必須為 1 至 ${MAX_HISTORY_CONTENT_LENGTH} 字元`,
      }
    }

    normalized.push({ role: entry.role, content })
  }

  return {
    valid: true,
    items: normalized.slice(-MAX_CHAT_HISTORY_ITEMS),
  }
}

/**
 * Self-scoped Azure OpenAI router:
 * - POST /api/me/ai/analyze (MVP personal hydration diagnostics)
 * - POST /api/me/ai/chat (Guardrail-protected WaterDrop hydration advisor)
 */
export function createAiRouter({
  db,
  requireAuth,
  aiService,
  nowFn = () => Date.now(),
}) {
  const router = Router()

  router.post('/ai/analyze', requireAuth, async (req, res, next) => {
    const rawDays = req.body?.days ?? req.query?.days
    const days = rawDays === undefined ? 7 : Number.parseInt(String(rawDays), 10)

    if (!Number.isInteger(days) || days < 1 || days > 30) {
      return res.status(400).json({
        error: 'VALIDATION_ERROR',
        message: 'days 必須為 1 至 30 之間的整數',
      })
    }

    try {
      const overview = getUserOverviewStats(db, req.user, {
        nowMs: nowFn(),
        days,
      })
      const result = await aiService.analyzeHydration({
        user: req.user,
        overview,
      })
      return res.status(200).json(result)
    } catch (err) {
      if (err instanceof AiServiceError) {
        return res.status(err.status).json({
          error: err.code,
          message: err.message,
        })
      }
      return next(err)
    }
  })

  router.post('/ai/chat', requireAuth, async (req, res, next) => {
    if (typeof req.body?.message !== 'string') {
      return res.status(400).json({
        error: 'VALIDATION_ERROR',
        message: '請輸入要詢問的內容（message 不可為空）',
      })
    }

    const message = req.body.message.trim()
    if (!message || message.length > MAX_CHAT_MESSAGE_LENGTH) {
      return res.status(400).json({
        error: 'VALIDATION_ERROR',
        message: `message 長度必須為 1 至 ${MAX_CHAT_MESSAGE_LENGTH} 字元`,
      })
    }

    const historyCheck = validateChatHistory(req.body?.history)
    if (!historyCheck.valid) {
      return res.status(400).json({
        error: 'VALIDATION_ERROR',
        message: historyCheck.message,
      })
    }

    try {
      const overview = getUserOverviewStats(db, req.user, {
        nowMs: nowFn(),
        days: 7,
      })
      const result = await aiService.chatWithAdvisor({
        user: req.user,
        overview,
        message,
        history: historyCheck.items,
      })
      return res.status(200).json(result)
    } catch (err) {
      if (err instanceof AiServiceError) {
        return res.status(err.status).json({
          error: err.code,
          message: err.message,
        })
      }
      return next(err)
    }
  })

  return router
}
