import { QueryClient, type Query } from '@tanstack/react-query'
import type { User } from '@/types'

export const AUTH_QUERY_KEY = ['auth', 'me'] as const
export const queryClient = new QueryClient({
  defaultOptions: {
    queries: { retry: 1, staleTime: 30_000, refetchOnWindowFocus: false },
  },
})
let generation = 0

export function sessionGeneration() { return generation }

export function replaceSession(user: User | null, client = queryClient, keepProfileRequest = false) {
  generation += 1
  // Preserve the active /me observer but cancel stale reads and remove all account data.
  const privateQueries = { predicate: (query: Query) => query.queryKey[0] !== 'auth' }
  void client.cancelQueries(keepProfileRequest ? privateQueries : undefined, { silent: true })
  client.removeQueries(privateQueries)
  client.getMutationCache().clear()
  client.setQueryData(AUTH_QUERY_KEY, user)
}

export function expireSession(requestGeneration: number, keepProfileRequest = false) {
  if (requestGeneration === generation) replaceSession(null, queryClient, keepProfileRequest)
}
