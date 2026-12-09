import { AxiosError, AxiosHeaders, type InternalAxiosRequestConfig } from 'axios'
import { describe, expect, it } from 'vitest'
import { shouldRetryRequest } from './transport'

function makeError(overrides: {
  method?: string
  status?: number
  code?: string
  retried?: boolean
  aborted?: boolean
}) {
  const controller = new AbortController()
  if (overrides.aborted) controller.abort()
  const config = {
    method: overrides.method ?? 'get',
    url: '/workspace',
    headers: new AxiosHeaders(),
    signal: controller.signal,
    ...(overrides.retried ? { __retried: true } : {}),
  } as InternalAxiosRequestConfig
  const response = overrides.status
    ? { status: overrides.status, statusText: '', headers: {}, config, data: {} }
    : undefined
  return new AxiosError('fail', overrides.code, config, undefined, response)
}

describe('shouldRetryRequest', () => {
  it('retries idempotent GET on transient network or gateway errors once', () => {
    expect(shouldRetryRequest(makeError({ method: 'get' }))).toBe(true)
    expect(shouldRetryRequest(makeError({ method: 'GET', status: 503 }))).toBe(true)
    expect(shouldRetryRequest(makeError({ method: 'get', status: 504 }))).toBe(true)
    expect(shouldRetryRequest(makeError({ method: 'get', retried: true }))).toBe(false)
  })

  it('never retries mutations, 4xx client errors, or canceled requests', () => {
    expect(shouldRetryRequest(makeError({ method: 'post' }))).toBe(false)
    expect(shouldRetryRequest(makeError({ method: 'get', status: 401 }))).toBe(false)
    expect(shouldRetryRequest(makeError({ method: 'get', status: 400 }))).toBe(false)
    expect(shouldRetryRequest(makeError({ method: 'get', code: 'ERR_CANCELED' }))).toBe(false)
    expect(shouldRetryRequest(makeError({ method: 'get', aborted: true }))).toBe(false)
  })
})
