import axios from 'axios'
import apiClient from './client'
import type { AuthResponse, User, LoginPayload, RegisterPayload } from '@/types'

export const authApi = {
  login: (payload: LoginPayload) =>
    apiClient.post<AuthResponse>('/auth/login', payload).then((r) => r.data.user),
  register: (payload: RegisterPayload) =>
    apiClient.post<AuthResponse>('/auth/register', payload).then((r) => r.data.user),
  logout: () => apiClient.post('/auth/logout').then((r) => r.data),
  me: (signal?: AbortSignal): Promise<User | null> =>
    apiClient.get<User>('/auth/me', { signal }).then((r) => r.data).catch((error: unknown) => {
      if (axios.isAxiosError(error) && error.response?.status === 401) return null
      throw error
    }),
}
