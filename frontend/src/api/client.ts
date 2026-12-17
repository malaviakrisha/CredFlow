import axios from 'axios'
import type { InternalAxiosRequestConfig } from 'axios'
import { expireSession, sessionGeneration } from '@/auth/session'

// Associate each Axios config with the session that started it. A late 401 from
// a previous account cannot sign out the account that replaced it.
const requestGenerations = new WeakMap<InternalAxiosRequestConfig, number>()

const baseURL = (import.meta.env.VITE_API_BASE_URL || '/api/v1').trim().replace(/\/+$/, '')
const apiClient = axios.create({
  baseURL: baseURL || '/api/v1',
  withCredentials: true,
  timeout: 30_000,
})

interface ErrorBody {
  error?: { message?: unknown; details?: unknown }
  detail?: unknown
}

export function getApiErrorMessage(error: unknown, fallback = 'Something went wrong. Please try again.'): string {
  if (axios.isAxiosError<ErrorBody>(error)) {
    const body = error.response?.data
    const detail = body?.error?.details
    const first = Array.isArray(detail) ? detail[0] : undefined
    if (first && typeof first.msg === 'string') {
      const field = Array.isArray(first.loc) ? first.loc.slice(1).join('.') : ''
      const message = first.msg.replace(/^Value error, /, '')
      return field ? field + ': ' + message : message
    }
    if (typeof body?.error?.message === 'string') return body.error.message
    if (typeof body?.detail === 'string') return body.detail
    if (!error.response) return 'Could not reach CredFlow. Check your connection and try again.'
    if (error.response.status >= 500) return 'CredFlow is temporarily unavailable. Please try again.'
    return fallback
  }
  return error instanceof Error && error.message ? error.message : fallback
}

apiClient.interceptors.request.use((config) => {
  requestGenerations.set(config, sessionGeneration())
  return config
})

apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    if (axios.isAxiosError(error) && !axios.isCancel(error)) {
      const route = (error.config?.url ?? '').split('?')[0]
      const publicAuthAction = /^\/auth\/(login|register|logout)$/.test(route)
      if (error.response?.status === 401 && !publicAuthAction && error.config) {
        expireSession(requestGenerations.get(error.config) ?? -1, route === '/auth/me')
      }
      error.message = getApiErrorMessage(error)
    }
    return Promise.reject(error)
  },
)

export default apiClient
