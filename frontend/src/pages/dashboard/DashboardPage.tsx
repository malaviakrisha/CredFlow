import { useQuery } from '@tanstack/react-query'
import {
  TrendingUp,
  TrendingDown,
  DollarSign,
  AlertCircle,
  Lightbulb,
  Sparkles,
  Loader2,
  ArrowUpRight,
} from 'lucide-react'
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Legend,
} from 'recharts'
import { analyticsApi } from '@/api/analytics'
import { formatCurrency } from '@/utils/format'
import { useAuth } from '@/hooks/useAuth'
import { Link } from 'react-router-dom'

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

  const {
    data: cashFlow,
    isLoading: cashFlowLoading,
  } = useQuery({
    queryKey: ['analytics', 'cashFlow'],
    queryFn: () => analyticsApi.cashFlow({ months: 6 }),
  })

  const {
    data: forecast,
    isLoading: forecastLoading,
  } = useQuery({
    queryKey: ['analytics', 'forecast'],
    queryFn: () => analyticsApi.forecast(),
  })

  const { data: insights } = useQuery({
    queryKey: ['analytics', 'insights'],
    queryFn: () => analyticsApi.insights(),
  })

  const chartData =
    cashFlow?.entries?.map((e) => ({
      period: e.period,
      'Cash Received': parseFloat(e.cash_received),
      'Costs Paid': parseFloat(e.costs_paid),
      'Net Flow': parseFloat(e.net_flow),
    })) ?? []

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
          Welcome back{user?.full_name ? `, ${user.full_name}` : ''}! Here's your financial overview and intelligent forecast.
        </p>
      </div>

      {/* Rule-Based Financial Risk Alerts */}
      {insights && insights.insights.length > 0 && (
        <div className="space-y-3">
          <div className="flex items-center gap-2">
            <Lightbulb className="h-4 w-4 text-amber-500" />
            <h2 className="font-semibold text-sm text-slate-900">
              Financial Insights & Risk Alerts ({insights.total_insights})
            </h2>
            {insights.critical_count > 0 && (
              <span className="badge-red text-xs">{insights.critical_count} Critical</span>
            )}
            {insights.warning_count > 0 && (
              <span className="badge-yellow text-xs">{insights.warning_count} Warning</span>
            )}
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {insights.insights.map((insight) => {
              const isCrit = insight.severity === 'critical'
              return (
                <div
                  key={insight.id}
                  className={`card p-4 border-l-4 transition-all ${
                    isCrit
                      ? 'border-l-red-500 bg-red-50/30'
                      : 'border-l-amber-500 bg-amber-50/30'
                  }`}
                >
                  <div className="flex items-start justify-between gap-2 mb-1.5">
                    <span
                      className={`text-xs font-semibold px-2 py-0.5 rounded-full ${
                        isCrit ? 'badge-red' : 'badge-yellow'
                      }`}
                    >
                      {insight.category.replace('_', ' ').toUpperCase()}
                    </span>
                    {insight.metric_value && (
                      <span className="text-xs font-bold text-slate-700">
                        {insight.metric_value}
                      </span>
                    )}
                  </div>
                  <h3 className="font-bold text-sm text-slate-900 mb-1">{insight.title}</h3>
                  <p className="text-xs text-slate-600 mb-2 leading-relaxed">{insight.message}</p>
                  <div className="pt-2 border-t border-slate-100 text-xs font-medium text-slate-700 flex items-center gap-1.5">
                    <Sparkles className="h-3 w-3 text-brand-600 shrink-0" />
                    <span>{insight.action_suggestion}</span>
                  </div>
                </div>
              )
            })}
          </div>
        </div>
      )}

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

      {/* Baseline Forecast Widget */}
      <div className="card p-6 bg-gradient-to-r from-slate-900 to-slate-800 text-white shadow-md">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div className="space-y-1">
            <div className="flex items-center gap-2">
              <span className="badge bg-brand-500/20 text-brand-300 border border-brand-400/30 text-xs">
                Phase 9 • Moving Average Engine
              </span>
              <span className="text-xs text-slate-400">Target Month: {forecast?.target_period ?? 'Next Month'}</span>
            </div>
            <h2 className="text-lg font-bold text-white">Trailing 3-Month Receipts Baseline</h2>
            <p className="text-xs text-slate-300 max-w-xl">
              {forecast?.message ?? 'Calculating automated statistical receipts baseline…'}
            </p>
          </div>

          <div className="text-left md:text-right shrink-0 bg-slate-800/80 p-4 rounded-xl border border-slate-700">
            {forecastLoading ? (
              <Loader2 className="h-6 w-6 animate-spin text-brand-400" />
            ) : forecast?.has_sufficient_data && forecast.predicted_receipts ? (
              <div>
                <p className="text-xs text-slate-400">Projected Next Month Cash In</p>
                <p className="text-2xl font-extrabold text-brand-400">
                  {formatCurrency(forecast.predicted_receipts, currency)}
                </p>
                {forecast.confidence_interval_low && forecast.confidence_interval_high && (
                  <p className="text-xs text-slate-400 mt-0.5">
                    Expected Range: {formatCurrency(forecast.confidence_interval_low, currency)} –{' '}
                    {formatCurrency(forecast.confidence_interval_high, currency)}
                  </p>
                )}
              </div>
            ) : (
              <div>
                <span className="badge-yellow text-xs">Cold Start Notice</span>
                <p className="text-xs text-slate-300 mt-1 max-w-xs">
                  {forecast?.history_months_used ?? 0}/3 distinct months recorded. Keep logging payments to unlock!
                </p>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Cash Flow Chart */}
      <div className="card p-6">
        <div className="flex items-center justify-between mb-6">
          <div>
            <h2 className="text-base font-semibold text-slate-900">Cash Flow (6 months)</h2>
            <p className="text-sm text-slate-500 mt-0.5">Monthly cash in vs. costs out</p>
          </div>
        </div>
        {cashFlowLoading ? (
          <div className="h-48 flex items-center justify-center">
            <Loader2 className="h-6 w-6 animate-spin text-brand-600" />
          </div>
        ) : chartData.length === 0 ? (
          <div className="h-48 flex items-center justify-center text-slate-400 text-sm">
            No cash flow data yet. Start recording payments!
          </div>
        ) : (
          <ResponsiveContainer width="100%" height={260}>
            <BarChart data={chartData} barCategoryGap="30%">
              <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
              <XAxis
                dataKey="period"
                tick={{ fontSize: 12, fill: '#64748b' }}
                axisLine={false}
                tickLine={false}
              />
              <YAxis
                tick={{ fontSize: 12, fill: '#64748b' }}
                axisLine={false}
                tickLine={false}
                tickFormatter={(v) => `₹${(v / 1000).toFixed(0)}k`}
              />
              <Tooltip
                formatter={(val: number, name: string) => [
                  formatCurrency(val.toString(), currency),
                  name,
                ]}
                contentStyle={{
                  borderRadius: '8px',
                  border: '1px solid #e2e8f0',
                  fontSize: '13px',
                }}
              />
              <Legend wrapperStyle={{ fontSize: '13px' }} />
              <Bar dataKey="Cash Received" fill="#22c55e" radius={[4, 4, 0, 0]} />
              <Bar dataKey="Costs Paid" fill="#f97316" radius={[4, 4, 0, 0]} />
              <Bar dataKey="Net Flow" fill="#0ea5e9" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        )}
      </div>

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
          {!overview?.active_projects || overview.active_projects.length === 0 ? (
            <div className="px-6 py-10 text-center text-slate-400 text-sm">
              No active projects. <Link to="/projects" className="text-brand-600 hover:underline">Create one →</Link>
            </div>
          ) : (
            overview.active_projects.map((p) => {
              const margin = parseFloat(p.profit_margin_percent)
              const marginColor =
                margin >= 40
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
                    {margin.toFixed(1)}%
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
