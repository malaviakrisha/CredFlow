import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { Link, Navigate } from 'react-router-dom'
import { ArrowRight, Loader2 } from 'lucide-react'
import { useAuth } from '@/hooks/useAuth'
import { getApiErrorMessage } from '@/api/client'
import { AuthFrame, AuthLabel } from './AuthFrame'

const loginSchema = z.object({
  email: z.string().email('Invalid email address'),
  password: z.string().min(1, 'Password is required'),
})
type LoginForm = z.infer<typeof loginSchema>

export default function LoginPage() {
  const { loginAsync, isLoggingIn, isAuthenticated } = useAuth()

  const {
    register,
    handleSubmit,
    setError,
    formState: { errors },
  } = useForm<LoginForm>({
    resolver: zodResolver(loginSchema),
  })

  if (isAuthenticated) {
    return <Navigate to="/dashboard" replace />
  }

  const onSubmit = async (data: LoginForm) => {
    try {
      await loginAsync(data)
    } catch (err) {
      setError('root', { message: getApiErrorMessage(err, 'Login failed. Please try again.') })
    }
  }

  return (
    <AuthFrame title="Welcome back" description="Sign in to your finance workspace." eyebrow="Account access"
      footer={<>Don’t have an account? <Link to="/register">Create one</Link></>}
    >
      <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
        <AuthLabel name="login-email" title="Email address" error={errors.email?.message}>
          <input {...register('email')} id="login-email" type="email" autoComplete="email" placeholder="you@example.com"
            className="input" aria-invalid={!!errors.email} aria-describedby={errors.email ? 'login-email-error' : undefined} />
        </AuthLabel>
        <AuthLabel name="login-password" title="Password" error={errors.password?.message}>
          <input {...register('password')} id="login-password" type="password" autoComplete="current-password"
            className="input" aria-invalid={!!errors.password} aria-describedby={errors.password ? 'login-password-error' : undefined} />
        </AuthLabel>
        {errors.root && <p className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800" role="alert">{errors.root.message}</p>}
        <button type="submit" disabled={isLoggingIn} className="btn-primary mt-2 w-full">
          {isLoggingIn ? 'Signing in…' : 'Sign in'}
          {isLoggingIn ? <Loader2 size={17} className="animate-spin" aria-hidden="true" /> : <ArrowRight size={17} aria-hidden="true" />}
        </button>
      </form>
    </AuthFrame>
  )
}
