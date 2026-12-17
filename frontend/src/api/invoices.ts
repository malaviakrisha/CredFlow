import apiClient from './client'
import type { Invoice, InvoiceCreate, InvoiceStatus } from '@/types'

export const invoicesApi = {
  list: (params?: { project_id?: string; client_id?: string; status?: InvoiceStatus; derived_status?: InvoiceStatus }) =>
    apiClient.get<Invoice[]>('/invoices', { params }).then((r) => r.data),

  get: (id: string) =>
    apiClient.get<Invoice>(`/invoices/${id}`).then((r) => r.data),

  create: (payload: InvoiceCreate) =>
    apiClient.post<Invoice>('/invoices', payload).then((r) => r.data),

  update: (id: string, payload: Partial<InvoiceCreate>) =>
    apiClient.patch<Invoice>(`/invoices/${id}`, payload).then((r) => r.data),

  cancel: (id: string) =>
    apiClient.patch<Invoice>(`/invoices/${id}`, { status: 'cancelled' }).then((r) => r.data),
}

