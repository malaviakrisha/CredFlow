import { useQuery } from '@tanstack/react-query'
import { AlertCircle, ArrowDownLeft, ArrowUpRight, CalendarDays, FolderKanban, Loader2, ReceiptText, Wallet } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { Link } from 'react-router-dom'
import { analyticsApi } from '@/api/analytics'
import { formatCurrency } from '@/utils/format'
import { useAuth } from '@/hooks/useAuth'
import { LedgerThreads } from '@/components/LedgerMark'
import { CashAnalyticsSection, FinancialInsightsSection } from './DashboardAnalytics'
import './dashboard.css'

function LedgerMetric({ title, value, subtext, to, icon: Icon, variant }: {
  title: string; value: string; subtext: string; to: string; icon: LucideIcon; variant: 'in' | 'out' | 'due'
}) {
  return (
    <Link className={`cf-money-metric cf-metric-${variant}`} to={to}>
      <span className="cf-metric-icon"><Icon size={18} strokeWidth={1.9} aria-hidden="true" /></span>
      <span className="cf-money-copy">
        <strong>{title}</strong>
        <span className="cf-money">{value}</span>
        <small>{subtext}</small>
      </span>
      <ArrowUpRight className="cf-metric-arrow" size={15} aria-hidden="true" />
    </Link>
  )
}

export default function DashboardPage() {
  const { user } = useAuth()
  const overview = useQuery({
    queryKey: ['analytics', 'overview'],
    queryFn: () => analyticsApi.overview(),
  })
  const data = overview.data
  const currency = data?.currency ?? user?.default_currency ?? 'INR'
  const money = (value: string | number) => formatCurrency(value, currency)
  const today = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short', year: 'numeric' }).format(new Date())

  return (
    <div className="cf-dashboard">
      <div className="cf-dash-header">
        <div>
          <p className="cf-eyebrow"><span className="cf-status-dot" /> Financial overview</p>
          <h1 className="cf-display">Dashboard</h1>
          <p className="cf-dash-welcome">Welcome back{user?.full_name ? `, ${user.full_name}` : ''}. See what came in, what went out, and what’s still owed.</p>
        </div>
        <span className="cf-dash-date"><CalendarDays size={15} aria-hidden="true" /><span>Today · {today}</span></span>
      </div>

      {overview.isPending && <div className="cf-dash-state" role="status"><Loader2 className="animate-spin" size={17} aria-hidden="true" /> Loading dashboard…</div>}
      {overview.isError && <div className="cf-dash-state" role="alert"><AlertCircle size={17} aria-hidden="true" /> Dashboard totals couldn’t load. <button type="button" className="btn-secondary" onClick={() => void overview.refetch()}>Retry totals</button></div>}
      {data && <>
        <section className="cf-ledger-hero" aria-labelledby="net-cash-heading">
          <div className="cf-ledger-hero-content">
            <div className="cf-hero-head"><span className="cf-hero-icon"><Wallet size={19} aria-hidden="true" /></span><h2 id="net-cash-heading">Net Cash Flow</h2></div>
            <p className="cf-hero-value cf-money">{money(data.net_cash_flow)}</p>
            <p className="cf-hero-description">Cash received minus costs paid</p>
            <p className="cf-hero-period">All-time totals in {currency}.</p>
          </div>
          <LedgerThreads className="cf-hero-threads" />
        </section>
        <div className="cf-money-grid">
          <LedgerMetric title="Cash Received" value={money(data.total_cash_received)} subtext="Incoming payments" to="/payments" icon={ArrowDownLeft} variant="in" />
          <LedgerMetric title="Costs Paid" value={money(data.total_costs_paid)} subtext="Outgoing payments" to="/expenses" icon={ArrowUpRight} variant="out" />
          <LedgerMetric title="Outstanding Receivables" value={money(data.outstanding_receivables)} subtext="Open invoices, excluding disputes" to="/invoices" icon={ReceiptText} variant="due" />
        </div>
        {(!!data.foreign_currency_records || (data.disputed_receivables && Number(data.disputed_receivables) !== 0)) && <div className="cf-dash-notice" role="status">
          <AlertCircle size={16} aria-hidden="true" />
          <div>
            {!!data.foreign_currency_records && <p>{data.foreign_currency_records} records in other currencies are excluded. No currency conversion was applied.</p>}
            {data.disputed_receivables && Number(data.disputed_receivables) !== 0 && <p>Disputed balance: {money(data.disputed_receivables)}.</p>}
          </div>
        </div>}
      </>}

      <CashAnalyticsSection />
      <FinancialInsightsSection />

      {data && <section className="cf-dash-panel" aria-labelledby="active-projects-heading">
        <div className="cf-panel-head">
          <div>
            <p className="cf-eyebrow">Project portfolio</p>
            <h2 id="active-projects-heading">Active Projects</h2>
            <p>Net cash and estimated margin by project.</p>
          </div>
          <Link to="/projects" className="btn-secondary">View projects <ArrowUpRight size={15} aria-hidden="true" /></Link>
        </div>
        {data.projects.length === 0 ? (
          <div className="cf-dash-empty"><FolderKanban size={22} aria-hidden="true" /><p>No active projects yet.</p><Link to="/projects">Open projects</Link></div>
        ) : (
          <ul className="cf-project-list">
            {data.projects.map((project) => {
              const margin = project.estimated_profit_margin_percent === null ? null : Number(project.estimated_profit_margin_percent)
              const marginTone = margin === null ? 'badge-slate' : margin >= 40 ? 'badge-positive' : margin >= 20 ? 'badge-yellow' : 'badge-red'
              return (
                <li key={project.project_id}>
                  <Link to={`/projects/${project.project_id}`} className="cf-project-row">
                    <span className="cf-project-icon"><FolderKanban size={19} aria-hidden="true" /></span>
                    <span className="cf-project-name"><strong>{project.project_name}</strong><small>{project.client_name}</small></span>
                    <span className="cf-project-totals"><strong className="cf-money">{money(project.net_cash_flow)}</strong><small>Net cash flow</small></span>
                    <span className={`${marginTone} cf-project-margin`}>{margin === null ? 'Margin not applicable' : `${margin.toFixed(1)}% margin`}</span>
                    <ArrowUpRight className="cf-project-arrow" size={16} aria-hidden="true" />
                  </Link>
                </li>
              )
            })}
          </ul>
        )}
      </section>}
    </div>
  )
}
