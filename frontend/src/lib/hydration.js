export const ML_PER_KG = 33
export const DEFAULT_GOAL_ML = 2000

export const PROFILE_LIMITS = {
  height: { min: 80, max: 250, unit: 'cm', label: '身高' },
  weight: { min: 20, max: 250, unit: 'kg', label: '體重' },
  goal: { min: 500, max: 6000, unit: 'mL', label: '每日目標' },
}

export const GOAL_SOURCE_LABELS = {
  custom: '自訂目標',
  weight_formula: '依體重自動計算',
  default: '系統預設',
}

export const STOP_REASON_META = {
  level_reached: { label: '滿水自動停泵', tone: 'mint' },
  cup_removed: { label: '中途移杯停止', tone: 'sunburst' },
  completed: { label: '完成取水', tone: 'blue' },
  timeout: { label: '逾時安全保護', tone: 'ember' },
  no_flow: { label: '無流量保護', tone: 'ember' },
  manual: { label: '手動停止', tone: 'lavender' },
}

export function getStopReasonMeta(reason) {
  return STOP_REASON_META[reason] ?? { label: reason || '已完成', tone: 'mist' }
}

const TAIPEI_DATE_TIME_FORMATTER = new Intl.DateTimeFormat('zh-TW', {
  timeZone: 'Asia/Taipei',
  month: '2-digit',
  day: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
  hour12: false,
})

export function formatTaipeiDateTime(isoString) {
  const ms = Date.parse(isoString)
  if (!Number.isFinite(ms)) {
    return '—'
  }
  return TAIPEI_DATE_TIME_FORMATTER.format(new Date(ms))
}

export function formatDuration(seconds) {
  if (!Number.isFinite(seconds) || seconds < 0) {
    return '—'
  }
  const rounded = Math.round(seconds)
  if (rounded < 60) {
    return `${rounded} 秒`
  }
  const mins = Math.floor(rounded / 60)
  const rem = rounded % 60
  return rem > 0 ? `${mins} 分 ${rem} 秒` : `${mins} 分`
}

export function suggestGoalFromWeight(weightKg) {
  if (Number.isFinite(weightKg) && weightKg >= PROFILE_LIMITS.weight.min) {
    return Math.round(weightKg * ML_PER_KG)
  }
  return DEFAULT_GOAL_ML
}

export function formatMl(value) {
  if (!Number.isFinite(value)) {
    return '—'
  }
  return `${Math.round(value).toLocaleString('zh-TW')} mL`
}

/**
 * Validate an optional numeric text field against a range.
 * Returns { value, error } where value is null for blank input.
 */
export function checkNumberField(raw, limits, { integer = false, required = false } = {}) {
  const trimmed = String(raw ?? '').trim()
  if (!trimmed) {
    return {
      value: null,
      error: required ? `請輸入${limits.label}` : null,
    }
  }

  const parsed = Number(trimmed)
  if (!Number.isFinite(parsed)) {
    return { value: null, error: `${limits.label}必須是數字` }
  }
  if (integer && !Number.isInteger(parsed)) {
    return { value: null, error: `${limits.label}必須是整數` }
  }
  if (parsed < limits.min || parsed > limits.max) {
    return {
      value: null,
      error: `${limits.label}需介於 ${limits.min}–${limits.max} ${limits.unit}`,
    }
  }
  return { value: parsed, error: null }
}
