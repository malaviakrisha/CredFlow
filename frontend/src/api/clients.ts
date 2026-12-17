import apiClient from './client'
import type { Client, ClientCreate, ClientListItem, ClientUpdate } from '@/types'

export const clientsApi = {
  list: (includeArchived = false) =>
    apiClient
      .get<ClientListItem[]>('/clients', { params: { include_archived: includeArchived } })
      .then((r) => r.data),

  get: (id: string) =>
    apiClient.get<Client>(`/clients/${id}`).then((r) => r.data),

  create: (payload: ClientCreate) =>
    apiClient.post<Client>('/clients', payload).then((r) => r.data),

  update: (id: string, payload: ClientUpdate) =>
    apiClient.patch<Client>(`/clients/${id}`, payload).then((r) => r.data),

  archive: (id: string) =>
    apiClient.patch<Client>(`/clients/${id}`, { is_archived: true }).then((r) => r.data),

  unarchive: (id: string) =>
    apiClient.patch<Client>(`/clients/${id}`, { is_archived: false }).then((r) => r.data),
}

