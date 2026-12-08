import { describe, expect, it } from 'vitest'
import { cn } from '@/lib/cn'

describe('cn class composition utility', () => {
  it('joins non-empty strings and skips falsy values', () => {
    expect(cn('px-4', null, undefined, false, '', '  py-2  ')).toBe('px-4 py-2')
  })

  it('supports nested arrays and conditional object maps', () => {
    const isHidden = false
    expect(
      cn('border', ['rounded-full', isHidden && 'hidden'], {
        'bg-carbon': true,
        'bg-ember': false,
        'text-paper-white': 1,
      }),
    ).toBe('border rounded-full bg-carbon text-paper-white')
  })
})
