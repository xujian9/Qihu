import { describe, expect, it } from 'vitest'
import { reconnectDelay } from './memoryEvents'

describe('reconnectDelay', () => {
  it('grows exponentially and caps at 30s base delay', () => {
    expect(reconnectDelay(0, 0)).toBe(1500)
    expect(reconnectDelay(1, 0)).toBe(3000)
    expect(reconnectDelay(2, 0)).toBe(6000)
    expect(reconnectDelay(3, 0)).toBe(12000)
    expect(reconnectDelay(10, 0)).toBe(30000)
  })

  it('adds bounded positive jitter', () => {
    expect(reconnectDelay(0, 1)).toBe(1875)
    expect(reconnectDelay(10, 1)).toBe(37500)
  })
})
