import apiClient from './client'
import type { Payment, PaymentCreate } from '@/types'

export const paymentsApi = {
  list: () =>
    apiClient.get<Payment[]>('/payments').then((r) => r.data),

  get: (id: string) =>
    apiClient.get<Payment>(`/payments/${id}`).then((r) => r.data),

  create: (payload: PaymentCreate) =>
    apiClient.post<Payment>('/payments', payload).then((r) => r.data),

  reverse: (id: string) =>
    apiClient.post<Payment>(`/payments/${id}/reverse`).then((r) => r.data),
}

