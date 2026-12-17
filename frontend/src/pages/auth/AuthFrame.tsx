import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { LedgerMark, LedgerThreads } from '@/components/LedgerMark'

export function AuthFrame({ title, description, eyebrow, children, footer }: {
  title: string; description: string; eyebrow: string; children: ReactNode; footer: ReactNode
}) {
  return (
    <div className="cf-auth">
      <div className="cf-auth-plaque">
        <Link to="/login" className="cf-brand" aria-label="CredFlow sign in"><LedgerMark /><span>CredFlow<small>FINANCE WORKSPACE</small></span></Link>
        <div className="cf-auth-pitch">
          <p className="cf-eyebrow">Built for independent work</p>
          <p className="cf-auth-headline">You do the work.<span>Know what it pays.</span></p>
          <p>See what’s been paid, what you’ve spent, and which invoices still need attention.</p>
        </div>
        <LedgerThreads className="cf-auth-thread" />
        <div className="cf-auth-capabilities"><span>Invoicing</span><span>Expenses</span><span>Cash flow</span></div>
      </div>
      <main className="cf-auth-panel">
        <div className="cf-auth-card">
          <p className="cf-eyebrow">{eyebrow}</p>
          <h1>{title}</h1>
          <p className="cf-auth-intro">{description}</p>
          {children}
          <div className="cf-auth-footer">{footer}</div>
        </div>
      </main>
    </div>
  )
}

export function AuthLabel({ name, title, error, children }: {
  name: string; title: string; error?: string; children: ReactNode
}) {
  return (
    <div>
      <label className="label" htmlFor={name}>{title}</label>
      {children}
      {error && <p className="error-text" id={name + '-error'}>{error}</p>}
    </div>
  )
}
