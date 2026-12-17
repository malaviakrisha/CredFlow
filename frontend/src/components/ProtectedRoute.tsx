import { Navigate, Outlet } from 'react-router-dom'
import { useAuth } from '@/hooks/useAuth'
import { Loader2 } from 'lucide-react'
import { getApiErrorMessage } from '@/api/client'

export default function ProtectedRoute() {
  const { isAuthenticated, isLoading, authError, retryAuth } = useAuth()

  if (isLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50">
        <div className="flex flex-col items-center gap-3 text-slate-500">
          <Loader2 className="h-8 w-8 animate-spin text-brand-600" />
          <p className="text-sm">Loading…</p>
        </div>
      </div>
    )
  }

  if (authError) {
    return (
      <div className="min-h-screen flex flex-col gap-3 items-center justify-center bg-slate-50" role="alert">
        <p>{getApiErrorMessage(authError, 'Could not check your session.')}</p>
        <button className="btn-secondary" onClick={() => void retryAuth()}>Try again</button>
      </div>
    )
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" replace />
  }

  return <Outlet />
}

