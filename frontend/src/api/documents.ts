import apiClient from './client'
import type { Document, DocumentConfirm } from '@/types'

export const documentsApi = {
  list: () =>
    apiClient.get<Document[]>('/documents').then((r) => r.data),

  get: (id: string) =>
    apiClient.get<Document>(`/documents/${id}`).then((r) => r.data),

  upload: (file: File, onProgress?: (pct: number) => void) => {
    const formData = new FormData()
    formData.append('file', file)
    return apiClient
      .post<Document>('/documents/upload', formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
        onUploadProgress: (evt) => {
          if (onProgress && evt.total) {
            onProgress(Math.round((evt.loaded * 100) / evt.total))
          }
        },
      })
      .then((r) => r.data)
  },

  confirm: (id: string, payload: DocumentConfirm) =>
    apiClient.post(`/documents/${id}/confirm`, payload).then((r) => r.data),

  reject: (id: string) =>
    apiClient.delete(`/documents/${id}`).then((r) => r.data),
}

