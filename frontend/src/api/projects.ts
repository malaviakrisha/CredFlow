import apiClient from './client'
import type { Project, ProjectCreate, ProjectUpdate, ProjectProfitability, ProjectStatus } from '@/types'

export const projectsApi = {
  list: (params?: { client_id?: string; status?: ProjectStatus }) =>
    apiClient.get<Project[]>('/projects', { params }).then((r) => r.data),

  get: (id: string) =>
    apiClient.get<Project>(`/projects/${id}`).then((r) => r.data),

  getProfitability: (id: string) =>
    apiClient.get<ProjectProfitability>(`/projects/${id}/profitability`).then((r) => r.data),

  create: (payload: ProjectCreate) =>
    apiClient.post<Project>('/projects', payload).then((r) => r.data),

  update: (id: string, payload: ProjectUpdate) =>
    apiClient.patch<Project>(`/projects/${id}`, payload).then((r) => r.data),
}

