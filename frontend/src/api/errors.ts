import type { Account, Role } from '../types'

export class RequestError extends Error {
  constructor(public status: number, message: string) {
    super(message)
  }
}

export const dayKey = (day = new Date()) =>
  [day.getFullYear(), String(day.getMonth() + 1).padStart(2, '0'), String(day.getDate()).padStart(2, '0')].join('-')

export const demoAccounts: Record<Role, Account> = {
  family: { role: 'family', name: '陈敏', elderId: 'lin' },
  elder: { role: 'elder', name: '林阿姨', elderId: 'lin' },
  admin: { role: 'admin', name: '管理员' },
}
