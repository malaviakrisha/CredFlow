import apiClient from './client'
import type { Expense, ExpenseCreate } from '@/types'

export const expensesApi = {
  list: (params?: { project_id?: string; category?: string }) =>
    apiClient.get<Expense[]>('/expenses', { params }).then((r) => r.data),

  get: (id: string) =>
    apiClient.get<Expense>(`/expenses/${id}`).then((r) => r.data),

  create: (payload: ExpenseCreate) =>
    apiClient.post<Expense>('/expenses', payload).then((r) => r.data),

  update: (id: string, payload: Partial<ExpenseCreate>) =>
    apiClient.patch<Expense>(`/expenses/${id}`, payload).then((r) => r.data),

  recordPayment: (expenseId: string, amount: string, paymentDate: string) =>
    apiClient
      .post(`/expenses/${expenseId}/payments`, { amount, payment_date: paymentDate })
      .then((r) => r.data),
}

