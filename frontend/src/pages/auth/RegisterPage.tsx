import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { Link, Navigate } from 'react-router-dom'
import { ArrowRight, Loader2 } from 'lucide-react'
import { useAuth } from '@/hooks/useAuth'
import { getApiErrorMessage } from '@/api/client'
import { AuthFrame, AuthLabel } from './AuthFrame'

const registerSchema = z
  .object({
    full_name: z.string().min(2, 'Full name must be at least 2 characters'),
    email: z.string().email('Invalid email address'),
    password: z
      .string()
      .min(8, 'Password must be at least 8 characters')
      .regex(/[A-Z]/, 'Must contain at least one uppercase letter')
      .regex(/[0-9]/, 'Must contain at least one number'),
    confirm_password: z.string(),
    default_currency: z.string().default('INR'),
  })
  .refine((d) => d.password === d.confirm_password, {
    message: 'Passwords do not match',
    path: ['confirm_password'],
  })

type RegisterForm = z.infer<typeof registerSchema>

const CURRENCIES = ['INR', 'USD', 'EUR', 'GBP', 'AUD', 'CAD']

export default function RegisterPage() {
  const { registerAsync, isRegistering, isAuthenticated } = useAuth()

  const {
    register,
    handleSubmit,
    setError,
    formState: { errors },
  } = useForm<RegisterForm>({
    resolver: zodResolver(registerSchema),
    defaultValues: { default_currency: 'INR' },
  })

  if (isAuthenticated) {
    return <Navigate to="/dashboard" replace />
  }

  const onSubmit = async (data: RegisterForm) => {
    try {
      const { confirm_password: _, ...payload } = data
      void _
      await registerAsync(payload)
    } catch (err) {
      setError('root', { message: getApiErrorMessage(err, 'Registration failed. Please try again.') })
    }
  }

  return (
    <AuthFrame title="Create your account" description="Keep your freelance income and expenses in one place." eyebrow="Set up your workspace"
      footer={<>Already have an account? <Link to="/login">Sign in</Link></>}
    >
      <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
        <AuthLabel name="register-name" title="Full name" error={errors.full_name?.message}>
          <input {...register('full_name')} id="register-name" type="text" autoComplete="name"
            className="input" aria-invalid={!!errors.full_name} aria-describedby={errors.full_name ? 'register-name-error' : undefined} />
        </AuthLabel>
        <AuthLabel name="register-email" title="Email address" error={errors.email?.message}>
          <input {...register('email')} id="register-email" type="email" autoComplete="email" placeholder="you@example.com"
            className="input" aria-invalid={!!errors.email} aria-describedby={errors.email ? 'register-email-error' : undefined} />
        </AuthLabel>
        <AuthLabel name="register-currency" title="Workspace currency">
          <select {...register('default_currency')} id="register-currency" className="input" aria-describedby="currency-note">
            {CURRENCIES.map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
          <p className="cf-auth-note" id="currency-note">Totals are reported in this currency without automatic conversion.</p>
        </AuthLabel>
        <div className="cf-auth-pair">
          <AuthLabel name="register-password" title="Password" error={errors.password?.message}>
            <input {...register('password')} id="register-password" type="password" autoComplete="new-password"
              className="input" aria-invalid={!!errors.password} aria-describedby={errors.password ? 'register-password-error password-note' : 'password-note'} />
          </AuthLabel>
          <AuthLabel name="confirm-password" title="Confirm password" error={errors.confirm_password?.message}>
            <input {...register('confirm_password')} id="confirm-password" type="password" autoComplete="new-password"
              className="input" aria-invalid={!!errors.confirm_password} aria-describedby={errors.confirm_password ? 'confirm-password-error' : undefined} />
          </AuthLabel>
        </div>
        <p className="cf-auth-note" id="password-note">Use at least 8 characters, including an uppercase letter and a number.</p>
        {errors.root && <p className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800" role="alert">{errors.root.message}</p>}
        <button type="submit" disabled={isRegistering} className="btn-primary mt-2 w-full">
          {isRegistering ? 'Creating account…' : 'Create account'}
          {isRegistering ? <Loader2 size={17} className="animate-spin" aria-hidden="true" /> : <ArrowRight size={17} aria-hidden="true" />}
        </button>
      </form>
    </AuthFrame>
  )
}
