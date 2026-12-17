import { useQuery } from '@tanstack/react-query'
import {
  TrendingUp,
  TrendingDown,
  DollarSign,
  AlertCircle,
  Loader2,
  ArrowUpRight,
} from 'lucide-react'
import { analyticsApi } from '@/api/analytics'
import { formatCurrency } from '@/utils/format'
import { useAuth } from '@/hooks/useAuth'
import { Link } from 'react-router-dom'
import { CashAnalyticsSection, FinancialInsightsSection } from './DashboardAnalytics'

function KpiCard({
  title,
  value,
  icon: Icon,
  trend,
  trendLabel,
  colorClass,
  currency,
}: {
  title: string
  value: string
  icon: React.ElementType
  trend?: 'up' | 'down' | 'neutral'
  trendLabel?: string
  colorClass: string
  currency?: string
}) {
  return (
    <div className="card p-6">
      <div className="flex items-center justify-between mb-4">
        <p className="text-sm font-medium text-slate-500">{title}</p>
        <div className={`p-2 rounded-lg ${colorClass}`}>
          <Icon className="h-5 w-5" />
        </div>
      </div>
      <p className="text-2xl font-bold text-slate-900">
        {formatCurrency(value, currency ?? 'INR')}
      </p>
      {trendLabel && (
        <div
          className={`flex items-center gap-1 mt-2 text-xs ${
            trend === 'up'
              ? 'text-green-600'
              : trend === 'down'
              ? 'text-red-600'
              : 'text-slate-500'
          }`}
        >
          {trend === 'up' && <TrendingUp className="h-3 w-3" />}
          {trend === 'down' && <TrendingDown className="h-3 w-3" />}
          {trendLabel}
        </div>
      )}
    </div>
  )
}

export default function DashboardPage() {
  const { user } = useAuth()
  const currency = user?.default_currency ?? 'INR'

  const {
    data: overview,
    isLoading: overviewLoading,
    error: overviewError,
  } = useQuery({
    queryKey: ['analytics', 'overview'],
    queryFn: () => analyticsApi.overview(),
  })

  if (overviewLoading) {
    return (
      <div className="flex items-center justify-center h-64">
        <Loader2 className="h-8 w-8 animate-spin text-brand-600" />
      </div>
    )
  }

  if (overviewError) {
    return (
      <div className="p-8">
        <div className="bg-red-50 border border-red-200 rounded-xl p-6 flex items-center gap-3">
          <AlertCircle className="h-5 w-5 text-red-500 shrink-0" />
          <p className="text-red-700 text-sm">Failed to load dashboard data. Please try again.</p>
        </div>
      </div>
    )
  }

  return (
    <div className="p-8 space-y-8">
      {/* Page header */}
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Dashboard</h1>
        <p className="text-slate-500 text-sm mt-1">
          Welcome back{user?.full_name ? `, ${user.full_name}` : ''}! Here's your financial overview and receipts forecast.
        </p>
      </div>

      <FinancialInsightsSection />

      <p className="text-sm text-slate-500">All-time totals in {overview?.currency ?? currency}. Outstanding excludes disputed invoices.</p>
      {overview?.foreign_currency_records ? <p role="status" className="text-sm text-amber-700">{overview.foreign_currency_records} records in other currencies are excluded from these totals. No currency conversion was applied.</p> : null}
      {overview?.disputed_receivables && overview.disputed_receivables !== '0.00' ? <p className="text-sm text-slate-600">Disputed balance: {formatCurrency(overview.disputed_receivables, overview.currency)}</p> : null}
      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-5">
        <KpiCard
          title="Net Cash Flow"
          value={overview?.net_cash_flow ?? '0'}
          icon={TrendingUp}
          colorClass="bg-brand-100 text-brand-700"
          currency={currency}
          trendLabel="Received minus Paid"
        />
        <KpiCard
          title="Cash Received"
          value={overview?.total_cash_received ?? '0'}
          icon={DollarSign}
          colorClass="bg-green-100 text-green-700"
          currency={currency}
          trend="up"
          trendLabel="Total incoming payments"
        />
        <KpiCard
          title="Costs Paid"
          value={overview?.total_costs_paid ?? '0'}
          icon={TrendingDown}
          colorClass="bg-orange-100 text-orange-700"
          currency={currency}
          trend="down"
          trendLabel="Total outgoing payments"
        />
        <KpiCard
          title="Outstanding Receivables"
          value={overview?.outstanding_receivables ?? '0'}
          icon={AlertCircle}
          colorClass="bg-yellow-100 text-yellow-700"
          currency={currency}
          trendLabel="Unpaid invoice balances"
        />
      </div>

      <CashAnalyticsSection />

      {/* Active Projects Profitability */}
      <div className="card">
        <div className="flex items-center justify-between px-6 py-4 border-b border-slate-100">
          <div>
            <h2 className="text-base font-semibold text-slate-900">Active Projects</h2>
            <p className="text-sm text-slate-500">Profitability breakdown</p>
          </div>
          <Link to="/projects" className="btn-secondary text-xs">
            View All <ArrowUpRight className="h-3 w-3" />
          </Link>
        </div>
        <div className="divide-y divide-slate-50">
          {!overview?.projects || overview.projects.length === 0 ? (
            <div className="px-6 py-10 text-center text-slate-400 text-sm">
              No active projects. <Link to="/projects" className="text-brand-600 hover:underline">Create one →</Link>
            </div>
          ) : (
            overview.projects.map((p) => {
              const margin = p.estimated_profit_margin_percent === null ? null : Number(p.estimated_profit_margin_percent)
              const marginColor =
                margin === null ? 'text-slate-600 bg-slate-50' : margin >= 40
                  ? 'text-green-600 bg-green-50'
                  : margin >= 20
                  ? 'text-yellow-600 bg-yellow-50'
                  : 'text-red-600 bg-red-50'
              return (
                <div key={p.project_id} className="px-6 py-4 flex items-center gap-4">
                  <div className="flex-1 min-w-0">
                    <p className="font-medium text-slate-900 text-sm truncate">{p.project_name}</p>
                    <p className="text-xs text-slate-500 truncate">{p.client_name}</p>
                  </div>
                  <div className="text-right shrink-0">
                    <p className="text-sm font-semibold text-slate-900">
                      {formatCurrency(p.net_cash_flow, currency)}
                    </p>
                    <p className="text-xs text-slate-400">Net Cash Flow</p>
                  </div>
                  <div className={`text-xs font-semibold px-2.5 py-1 rounded-full ${marginColor}`}>
                    {margin === null ? 'Not applicable' : `${margin.toFixed(1)}%`}
                  </div>
                  <Link to={`/projects/${p.project_id}`} className="text-slate-400 hover:text-brand-600">
                    <ArrowUpRight className="h-4 w-4" />
                  </Link>
                </div>
              )
            })
          )}
        </div>
      </div>
    </div>
  )
}
