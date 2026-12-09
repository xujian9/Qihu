import axios, { type InternalAxiosRequestConfig } from 'axios'

interface RetryableConfig extends InternalAxiosRequestConfig {
  __retried?: boolean
}

const RETRYABLE_STATUS = new Set([502, 503, 504])

export const transport = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || '/api/v1',
  timeout: 12000,
  withCredentials: true,
})

export const unauthorized = (error: unknown) =>
  axios.isAxiosError(error) && error.response?.status === 401

export function shouldRetryRequest(error: unknown): boolean {
  if (!axios.isAxiosError(error)) return false
  if (error.code === 'ERR_CANCELED') return false
  const config = error.config as RetryableConfig | undefined
  if (!config || config.__retried) return false
  if ((config.method || 'get').toLowerCase() !== 'get') return false
  if (config.signal?.aborted) return false
  if (!error.response) return true
  return RETRYABLE_STATUS.has(error.response.status)
}

transport.interceptors.response.use(undefined, async (error: unknown) => {
  if (!shouldRetryRequest(error) || !axios.isAxiosError(error) || !error.config) {
    throw error
  }
  const config = error.config as RetryableConfig
  config.__retried = true
  await new Promise<void>((resolve) => setTimeout(resolve, 450))
  if (config.signal?.aborted) throw error
  return transport.request(config)
})
