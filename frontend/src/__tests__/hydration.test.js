import { describe, expect, it } from 'vitest'
import {
  checkNumberField,
  DEFAULT_GOAL_ML,
  formatMl,
  PROFILE_LIMITS,
  suggestGoalFromWeight,
} from '@/lib/hydration'

describe('hydration utilities', () => {
  it('computes suggested daily water goal from weight or falls back to default', () => {
    expect(suggestGoalFromWeight(68)).toBe(2244)
    expect(suggestGoalFromWeight(70)).toBe(2310)
    expect(suggestGoalFromWeight(19)).toBe(DEFAULT_GOAL_ML)
    expect(suggestGoalFromWeight(null)).toBe(DEFAULT_GOAL_ML)
    expect(suggestGoalFromWeight(Number.NaN)).toBe(DEFAULT_GOAL_ML)
  })

  it('formats milliliter values cleanly', () => {
    expect(formatMl(2244)).toBe('2,244 mL')
    expect(formatMl(2000.4)).toBe('2,000 mL')
    expect(formatMl(null)).toBe('—')
    expect(formatMl(undefined)).toBe('—')
  })

  it('validates numeric field boundaries, blank inputs, and integer constraints', () => {
    expect(checkNumberField('', PROFILE_LIMITS.height)).toEqual({ value: null, error: null })
    expect(checkNumberField('  ', PROFILE_LIMITS.height, { required: true })).toEqual({
      value: null,
      error: '請輸入身高',
    })

    expect(checkNumberField('abc', PROFILE_LIMITS.weight)).toEqual({
      value: null,
      error: '體重必須是數字',
    })

    expect(checkNumberField('2100.5', PROFILE_LIMITS.goal, { integer: true })).toEqual({
      value: null,
      error: '每日目標必須是整數',
    })

    expect(checkNumberField('79', PROFILE_LIMITS.height)).toEqual({
      value: null,
      error: '身高需介於 80–250 cm',
    })
    expect(checkNumberField('251', PROFILE_LIMITS.weight)).toEqual({
      value: null,
      error: '體重需介於 20–250 kg',
    })
    expect(checkNumberField('499', PROFILE_LIMITS.goal, { integer: true })).toEqual({
      value: null,
      error: '每日目標需介於 500–6000 mL',
    })
    expect(checkNumberField('6001', PROFILE_LIMITS.goal, { integer: true })).toEqual({
      value: null,
      error: '每日目標需介於 500–6000 mL',
    })

    expect(checkNumberField('80', PROFILE_LIMITS.height)).toEqual({ value: 80, error: null })
    expect(checkNumberField('250', PROFILE_LIMITS.weight)).toEqual({ value: 250, error: null })
    expect(checkNumberField('2600', PROFILE_LIMITS.goal, { integer: true })).toEqual({
      value: 2600,
      error: null,
    })
  })
})
