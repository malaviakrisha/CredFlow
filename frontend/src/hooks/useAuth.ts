import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'
import { authApi } from '@/api/auth'
import { AUTH_QUERY_KEY, replaceSession } from '@/auth/session'
import type { LoginPayload, RegisterPayload, User } from '@/types'

export { AUTH_QUERY_KEY }

export function useAuth() {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const { data: user, isLoading, error, refetch } = useQuery({
    queryKey: AUTH_QUERY_KEY,
    queryFn: ({ signal }) => authApi.me(signal),
    retry: false,
    staleTime: 5 * 60 * 1000,
    refetchOnWindowFocus: true,
  })

  const signedIn = (account: User) => {
    replaceSession(account, queryClient)
    navigate('/dashboard', { replace: true })
  }

  const loginMutation = useMutation({
    mutationFn: (payload: LoginPayload) => authApi.login(payload),
    onSuccess: signedIn,
  })
  const registerMutation = useMutation({
    mutationFn: (payload: RegisterPayload) => authApi.register(payload),
    onSuccess: signedIn,
  })
  const logoutMutation = useMutation({
    mutationFn: authApi.logout,
    onSuccess: () => {
      replaceSession(null, queryClient)
      navigate('/login', { replace: true })
    },
  })

  return {
    user: user ?? null,
    isLoading,
    authError: error,
    retryAuth: refetch,
    isAuthenticated: !!user && !error,
    login: loginMutation.mutate,
    loginAsync: loginMutation.mutateAsync,
    loginError: loginMutation.error,
    isLoggingIn: loginMutation.isPending,
    register: registerMutation.mutate,
    registerAsync: registerMutation.mutateAsync,
    registerError: registerMutation.error,
    isRegistering: registerMutation.isPending,
    logout: logoutMutation.mutate,
    logoutError: logoutMutation.error,
    isLoggingOut: logoutMutation.isPending,
  }
}
