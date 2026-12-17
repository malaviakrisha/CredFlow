import apiClient from './client'
import type { User, LoginPayload, RegisterPayload } from '@/types'

export const authApi = {
  login: (payload: LoginPayload) =>
    apiClient.post<User>('/auth/login', payload).then((r) => r.data),

  register: (payload: RegisterPayload) =>
    apiClient.post<User>('/auth/register', payload).then((r) => r.data),

  logout: () => apiClient.post('/auth/logout').then((r) => r.data),

  me: () => apiClient.get<User>('/auth/me').then((r) => r.data),
}

