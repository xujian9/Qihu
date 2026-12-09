import { expect, it } from 'vitest'
import { shanghaiDate } from './carePlanning'

it('uses the care schedule day at the Shanghai calendar boundary', () => {
  expect(shanghaiDate(new Date('2026-12-06T15:59:00Z'))).toBe('2026-12-06')
  expect(shanghaiDate(new Date('2026-12-06T16:00:00Z'))).toBe('2026-12-07')
})
