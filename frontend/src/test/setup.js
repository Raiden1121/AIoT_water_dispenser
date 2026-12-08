import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach } from 'vitest'

if (typeof globalThis.ResizeObserver === 'undefined') {
  globalThis.ResizeObserver = class ResizeObserver {
    constructor(callback) {
      this._callback = callback
    }
    observe(target) {
      this._callback?.([
        {
          target,
          contentRect: { width: 480, height: 240, top: 0, left: 0, bottom: 240, right: 480 },
        },
      ])
    }
    unobserve() {}
    disconnect() {}
  }
}

afterEach(() => {
  cleanup()
})
