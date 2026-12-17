import { Suspense, useEffect, useRef, useState } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import {
  ArrowUpRight, ChevronRight, CreditCard, FileSearch, FileText,
  FolderKanban, LayoutDashboard, LogOut, Menu, Receipt, Users, X,
} from 'lucide-react'
import { useAuth } from '@/hooks/useAuth'
import { getApiErrorMessage } from '@/api/client'
import { LedgerMark } from './LedgerMark'

const groups = [
  { label: 'Overview', links: [{ to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard }] },
  {
    label: 'Money', links: [
      { to: '/invoices', label: 'Invoices', icon: FileText },
      { to: '/payments', label: 'Payments', icon: CreditCard },
      { to: '/expenses', label: 'Expenses', icon: Receipt },
    ],
  },
  {
    label: 'Management', links: [
      { to: '/clients', label: 'Clients', icon: Users },
      { to: '/projects', label: 'Projects', icon: FolderKanban },
      { to: '/documents', label: 'OCR Studio', icon: FileSearch },
    ],
  },
]

function Sidebar({ onNavigate, onDismiss }: { onNavigate?: () => void; onDismiss?: () => void }) {
  const { user, logout, isLoggingOut, logoutError } = useAuth()
  const displayName = user?.full_name ?? 'User'
  const initials = (user?.full_name?.trim() || user?.email || 'User').split(/\s+/).slice(0, 2).map((part) => part[0]?.toUpperCase()).join('')
  return (
    <div className="cf-rail">
      <div className="cf-rail-head">
        <Link to="/dashboard" className="cf-brand" aria-label="CredFlow home" onClick={onNavigate}>
          <LedgerMark />
          <span>CredFlow<small>FINANCE WORKSPACE</small></span>
        </Link>
        {onDismiss && <button type="button" className="cf-icon-button cf-rail-close" aria-label="Close navigation" onClick={onDismiss}><X size={21} /></button>}
      </div>
      <nav className="cf-navigation" aria-label="Workspace navigation">
        {groups.map(({ label, links }) => (
          <div className="cf-nav-group" key={label}>
            <p>{label}</p>
            {links.map(({ label: itemLabel, to, icon: Icon }) => (
              <NavLink key={to} to={to} onClick={onNavigate}>
                <Icon size={17} strokeWidth={1.9} aria-hidden="true" />
                <span>{itemLabel}</span>
                <ChevronRight className="cf-nav-chevron" size={14} aria-hidden="true" />
              </NavLink>
            ))}
          </div>
        ))}
      </nav>
      <div className="cf-rail-footer">
        <div className="cf-profile">
          <span aria-hidden="true" className="cf-avatar">{initials}</span>
          <div className="cf-profile-text"><strong>{displayName}</strong><small>{user?.email}</small></div>
        </div>
        <button type="button" onClick={() => logout()} disabled={isLoggingOut} className="cf-logout">
          <LogOut size={16} aria-hidden="true" /> {isLoggingOut ? 'Signing out…' : 'Sign out'}
        </button>
        {logoutError && <p className="mt-1 text-sm text-red-200" role="alert">
          {getApiErrorMessage(logoutError, 'Could not sign out. Please try again.')}
        </p>}
      </div>
    </div>
  )
}

export default function Layout() {
  const { pathname } = useLocation()
  const { user } = useAuth()
  const [open, setOpen] = useState(false)
  const drawer = useRef<HTMLDialogElement>(null)
  const main = useRef<HTMLElement>(null)
  const current = groups.flatMap((group) => group.links).find(({ to }) => pathname === to || pathname.startsWith(to + '/'))
  const [isDesktop, setIsDesktop] = useState(() => window.matchMedia('(min-width: 960px)').matches)

  useEffect(() => {
    const query = window.matchMedia('(min-width: 960px)')
    const change = (event: MediaQueryListEvent) => {
      setIsDesktop(event.matches)
      if (event.matches) setOpen(false)
    }
    query.addEventListener('change', change)
    return () => query.removeEventListener('change', change)
  }, [])

  useEffect(() => {
    if (open && !drawer.current?.open) drawer.current?.showModal()
    else if (!open && drawer.current?.open) drawer.current.close()
  }, [open])

  function goToContent() {
    drawer.current?.close()
    setOpen(false)
    window.requestAnimationFrame(() => main.current?.focus())
  }

  return (
    <div className="cf-app">
      <a className="cf-skip" href="#workspace-content">Skip to content</a>
      {isDesktop && <aside className="cf-desktop-rail" aria-label="CredFlow sidebar"><Sidebar /></aside>}
      {!isDesktop && (
        <dialog
          className="cf-drawer"
          id="workspace-navigation"
          ref={drawer}
          aria-label="Workspace menu"
          onClose={() => setOpen(false)}
          onClick={(event) => { if (event.target === event.currentTarget) setOpen(false) }}
        >
          <Sidebar onNavigate={goToContent} onDismiss={() => setOpen(false)} />
        </dialog>
      )}
      <div className="cf-workspace">
        <header className="cf-topbar">
          <div className="cf-topbar-left">
            {!isDesktop && <button type="button" className="cf-icon-button" aria-label="Open navigation" aria-controls="workspace-navigation" aria-expanded={open} onClick={() => setOpen(true)}><Menu size={21} /></button>}
            <div className="cf-breadcrumb"><span>Workspace</span><ChevronRight size={13} aria-hidden="true" /><strong>{current?.label ?? 'Dashboard'}</strong></div>
          </div>
          <div className="cf-topbar-right">
            <span className="cf-currency" aria-label={`Workspace currency: ${user?.default_currency ?? 'INR'}`}><span aria-hidden="true" />{user?.default_currency ?? 'INR'}</span>
            {isDesktop && pathname === '/dashboard' && <Link className="cf-topbar-link" to="/invoices">Invoices <ArrowUpRight size={15} aria-hidden="true" /></Link>}
          </div>
        </header>
        <main id="workspace-content" tabIndex={-1} className="cf-main" ref={main}>
          <Suspense fallback={<p role="status" className="cf-route-loading">Loading page…</p>}><Outlet /></Suspense>
        </main>
      </div>
    </div>
  )
}
