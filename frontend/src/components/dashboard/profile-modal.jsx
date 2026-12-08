import { useState } from 'react'
import { RotateCcw } from 'lucide-react'
import { Badge, Button, Card, Dialog, Input } from '@/components/ui'
import { ApiError } from '@/lib/api'
import {
  checkNumberField,
  DEFAULT_GOAL_ML,
  formatMl,
  GOAL_SOURCE_LABELS,
  PROFILE_LIMITS,
  suggestGoalFromWeight,
} from '@/lib/hydration'

function computePreview(weightText, customGoalText) {
  const goalCheck = checkNumberField(customGoalText, PROFILE_LIMITS.goal, { integer: true })
  if (customGoalText.trim() !== '' && !goalCheck.error && goalCheck.value !== null) {
    return { goalMl: goalCheck.value, source: 'custom' }
  }

  const weightCheck = checkNumberField(weightText, PROFILE_LIMITS.weight)
  if (weightText.trim() !== '' && !weightCheck.error && weightCheck.value !== null) {
    return { goalMl: suggestGoalFromWeight(weightCheck.value), source: 'weight_formula' }
  }

  return { goalMl: DEFAULT_GOAL_ML, source: 'default' }
}

function ProfileForm({ user, onSave, onClose }) {
  const [heightText, setHeightText] = useState(
    user?.height_cm != null ? String(user.height_cm) : '',
  )
  const [weightText, setWeightText] = useState(
    user?.weight_kg != null ? String(user.weight_kg) : '',
  )
  const [customGoalText, setCustomGoalText] = useState(
    user?.daily_goal_ml != null ? String(user.daily_goal_ml) : '',
  )
  const [fieldErrors, setFieldErrors] = useState({ height: null, weight: null, goal: null })
  const [submitError, setSubmitError] = useState(null)
  const [saving, setSaving] = useState(false)

  const preview = computePreview(weightText, customGoalText)

  async function handleSubmit(event) {
    event.preventDefault()

    const heightCheck = checkNumberField(heightText, PROFILE_LIMITS.height)
    const weightCheck = checkNumberField(weightText, PROFILE_LIMITS.weight)
    const goalCheck = checkNumberField(customGoalText, PROFILE_LIMITS.goal, { integer: true })

    if (heightCheck.error || weightCheck.error || goalCheck.error) {
      setFieldErrors({
        height: heightCheck.error,
        weight: weightCheck.error,
        goal: goalCheck.error,
      })
      return
    }

    setFieldErrors({ height: null, weight: null, goal: null })
    setSubmitError(null)
    setSaving(true)

    try {
      await onSave({
        height_cm: heightCheck.value,
        weight_kg: weightCheck.value,
        daily_goal_ml: goalCheck.value,
      })
      onClose()
    } catch (error) {
      setSubmitError(error instanceof ApiError ? error.message : '儲存失敗，請稍後再試')
      setSaving(false)
    }
  }

  return (
    <form className="space-y-4" onSubmit={handleSubmit} noValidate>
      <div className="grid gap-4 sm:grid-cols-2">
        <Input
          label="身高"
          name="height_cm"
          type="number"
          inputMode="decimal"
          suffix="cm"
          placeholder="例如 174"
          hint="80–250 cm（選填）"
          value={heightText}
          error={fieldErrors.height}
          onChange={(event) => {
            setHeightText(event.target.value)
            if (fieldErrors.height) {
              setFieldErrors((prev) => ({ ...prev, height: null }))
            }
          }}
        />
        <Input
          label="體重"
          name="weight_kg"
          type="number"
          inputMode="decimal"
          suffix="kg"
          placeholder="例如 68"
          hint="20–250 kg（× 33 mL）"
          value={weightText}
          error={fieldErrors.weight}
          onChange={(event) => {
            setWeightText(event.target.value)
            if (fieldErrors.weight) {
              setFieldErrors((prev) => ({ ...prev, weight: null }))
            }
          }}
        />
      </div>

      <div className="space-y-2">
        <Input
          label="自訂每日目標（選填）"
          name="daily_goal_ml"
          type="number"
          inputMode="numeric"
          suffix="mL"
          placeholder="留空即依體重自動計算"
          hint="500–6000 整數；留空將自動套用體重公式"
          value={customGoalText}
          error={fieldErrors.goal}
          onChange={(event) => {
            setCustomGoalText(event.target.value)
            if (fieldErrors.goal) {
              setFieldErrors((prev) => ({ ...prev, goal: null }))
            }
          }}
        />

        {customGoalText.trim() !== '' ? (
          <Button
            variant="ghost"
            size="sm"
            onClick={() => {
              setCustomGoalText('')
              setFieldErrors((prev) => ({ ...prev, goal: null }))
            }}
          >
            <RotateCcw className="size-3.5" aria-hidden="true" />
            恢復依體重自動換算
          </Button>
        ) : null}
      </div>

      <Card surface="sky" radius="md" padding="sm">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="text-xs font-bold text-carbon/75">預估每日建議目標</span>
          <Badge tone={preview.source === 'custom' ? 'violet' : 'mint'} size="sm">
            {GOAL_SOURCE_LABELS[preview.source]}
          </Badge>
        </div>
        <p className="mt-1 text-2xl font-extrabold tabular-nums">
          {formatMl(preview.goalMl)}
        </p>
      </Card>

      {submitError ? (
        <p role="alert" className="text-sm font-bold text-ember">
          {submitError}
        </p>
      ) : null}

      <div className="mt-6 flex flex-wrap items-center justify-end gap-3">
        <Button variant="secondary" onClick={onClose} disabled={saving}>
          取消
        </Button>
        <Button type="submit" variant="primary" disabled={saving}>
          {saving ? '儲存中...' : '儲存設定'}
        </Button>
      </div>
    </form>
  )
}

export function ProfileModal({ open, onClose, user, onSave }) {
  return (
    <Dialog
      open={open}
      onClose={onClose}
      title="編輯個人身體數值"
      description="設定您的身高、體重與每日建議飲水目標，用於儀表板達成率計算與 AI 顧問分析。"
      surface="white"
    >
      {open && user ? (
        <ProfileForm user={user} onSave={onSave} onClose={onClose} />
      ) : null}
    </Dialog>
  )
}
