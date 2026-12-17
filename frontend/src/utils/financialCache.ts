import type { QueryClient } from '@tanstack/react-query'

export function refreshFinancialViews(client: QueryClient) {
  return Promise.all(['analytics', 'clients', 'projects', 'invoices', 'payments', 'expenses', 'documents']
    .map(key => client.invalidateQueries({ queryKey: [key] })))
}
