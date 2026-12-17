import { useQuery } from '@tanstack/react-query'
import { Activity, ChevronDown, CircleAlert, Lightbulb, ScanLine } from 'lucide-react'
import { Bar, CartesianGrid, ComposedChart, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { analyticsApi } from '@/api/analytics'
import { getApiErrorMessage } from '@/api/client'
import type { CashFlowData, ForecastResponse } from '@/types'
import { formatCurrency, formatDate, localDateInputValue } from '@/utils/format'

function periodLabel(period: string, year = false) {
  const [y, m] = period.split('-').map(Number)
  return y && m ? new Intl.DateTimeFormat('en-GB', { month: 'short', ...(year ? { year: 'numeric' } : {}), timeZone: 'UTC' }).format(new Date(Date.UTC(y, m - 1))) : period
}

function ReadError({ subject, error, retry }: { subject: string; error: unknown; retry: () => void }) {
  return (
    <div role="alert" className="cf-analytics-error">
      <CircleAlert size={17} aria-hidden="true" />
      <div><p>{getApiErrorMessage(error, `Could not load ${subject}.`)}</p>
      <button type="button" onClick={retry}>Retry {subject}</button></div>
    </div>
  )
}

export function FinancialInsightsSection() {
  const referenceDate = localDateInputValue()
  const query = useQuery({
    queryKey: ['analytics', 'insights', referenceDate],
    queryFn: () => analyticsApi.insights({ reference_date: referenceDate }),
  })
  return (
    <section aria-labelledby="financial-insights-heading" className="cf-dash-panel">
      <div className="cf-panel-head">
        <div>
          <p className="cf-eyebrow">Attention needed</p>
          <h2 id="financial-insights-heading">Financial insights{query.data && <span className="cf-insight-count">{query.data.total_insights}</span>}</h2>
          {query.data && <p>Based on records through {formatDate(query.data.as_of_date)}.</p>}
        </div>
        <span className="cf-panel-icon"><Lightbulb size={19} aria-hidden="true" /></span>
      </div>
      {query.isPending && <p role="status" className="cf-analytics-state">Loading financial insights…</p>}
      {query.isError && <ReadError subject="insights" error={query.error} retry={() => { void query.refetch() }} />}
      {query.data && (query.data.insights.length === 0 ? (
        <p className="cf-analytics-state">No alerts from the records in this workspace.</p>
      ) : (
        <ul className="cf-insight-list">
          {query.data.insights.map((insight) => (
            <li key={insight.id} className="cf-insight">
              <p className={`cf-insight-status cf-insight-${insight.severity}`}>{insight.severity}</p>
              <h3>{insight.title}</h3>
              <p>{insight.message}</p>
              <p className="cf-insight-action">{insight.action_suggestion}</p>
            </li>
          ))}
        </ul>
      ))}
    </section>
  )
}

function Forecast({ data }: { data: ForecastResponse }) {
  return (
    <div className="cf-forecast-body">
      <p className="cf-forecast-month">{periodLabel(data.target_period, true)} estimate</p>
      {data.has_sufficient_data ? (
        <>
          <p className="cf-forecast-value cf-money">{formatCurrency(data.predicted_receipts, data.currency)}</p>
          {data.variability_low !== null && data.variability_high !== null && (
            <div className="cf-forecast-range">
              <p>Historical variability</p>
              <strong className="cf-money">{formatCurrency(data.variability_low, data.currency)} to {formatCurrency(data.variability_high, data.currency)}</strong>
              <p>This is not a guaranteed range.</p>
            </div>
          )}
        </>
      ) : (
        <p className="cf-forecast-insufficient">Not enough history to estimate receipts.</p>
      )}
      <dl className="cf-forecast-inputs" aria-label="Forecast inputs">
        {data.required_periods.map((month) => {
          const entry = data.monthly_history.find((item) => item.period === month)
          return (
            <div key={month}>
              <dt>{periodLabel(month, true)}</dt>
              <dd className="cf-money">{entry ? formatCurrency(entry.amount, data.currency) : 'Not tracked'}</dd>
            </div>
          )
        })}
      </dl>
      <p className="cf-forecast-message">{data.message}</p>
    </div>
  )
}

function CashFlow({ data }: { data: CashFlowData }) {
  const points = data.entries.map((entry) => ({
    period: entry.period,
    'Cash received': Number(entry.cash_received),
    'Costs paid': Number(entry.costs_paid),
    'Net cash flow': Number(entry.net_flow),
  }))
  const hasActivity = points.some((point) => point['Cash received'] !== 0 || point['Costs paid'] !== 0)
  return (
    <div className="cf-cash-body">
      <p className="cf-cash-dates">
        {formatDate(data.period_start)} to {formatDate(data.as_of_date)} · {data.currency}{data.entries.some((entry) => entry.is_partial) && ' · Month to date for latest month'}
      </p>
      {hasActivity ? (
        <>
          <div aria-hidden="true" className="cf-chart">
            <ResponsiveContainer width="100%" height="100%" minWidth={0}>
              <ComposedChart data={points} margin={{ top: 16, right: 8, bottom: 0, left: -6 }} barCategoryGap="22%" accessibilityLayer={false}>
                <defs><pattern id="cf-chart-costs" width="5" height="5" patternUnits="userSpaceOnUse">
                  <rect width="5" height="5" fill="#a0672a" /><path d="M-1 1 1-1m-2 7 7-7M4 6l2-2" stroke="#f5d5ac" strokeWidth="1.15" />
                </pattern></defs>
                <CartesianGrid vertical={false} strokeDasharray="4 4" stroke="#d6e0f0" />
                <XAxis dataKey="period" tickFormatter={(period: string) => periodLabel(period)} axisLine={false} tickLine={false} tickMargin={9} interval={0} tick={{ fontSize: 11, fill: '#283b5c' }} />
                <YAxis tickLine={false} axisLine={false} tick={{ fontSize: 10, fill: '#283b5c' }} width={42}
                  tickFormatter={(value: number) => new Intl.NumberFormat('en-IN', { notation: 'compact' }).format(value)} />
                <ReferenceLine y={0} stroke="#6b7d9b" strokeWidth={1.25} />
                <Tooltip labelFormatter={(period) => periodLabel(String(period), true)} formatter={(value: number, label: string) => [formatCurrency(value, data.currency), label]} contentStyle={{ borderColor: '#d6e0f0', borderRadius: 10, fontSize: 12 }} />
                <Bar dataKey="Cash received" fill="#304fcf" maxBarSize={28} radius={[4, 4, 0, 0]} isAnimationActive={false} />
                <Bar dataKey="Costs paid" fill="url(#cf-chart-costs)" stroke="#8d5f32" strokeWidth={0.7} maxBarSize={28} radius={[4, 4, 0, 0]} isAnimationActive={false} />
                <Line dataKey="Net cash flow" stroke="#152b41" strokeWidth={2.2} dot={{ r: 3, fill: '#f0f4ff', strokeWidth: 1.7 }} isAnimationActive={false} />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
          <ul className="cf-chart-key" aria-label="Chart key"><li className="cf-key-in">Cash received</li><li className="cf-key-out">Costs paid</li><li className="cf-key-net">Net cash flow</li></ul>
        </>
      ) : (
        <p className="cf-analytics-state">No cash was recorded in this period.</p>
      )}
      <details className="cf-chart-details">
        <summary><span>Monthly breakdown</span><ChevronDown size={15} aria-hidden="true" /></summary>
        <div className="cf-chart-table-scroll" role="region" aria-label="Scrollable monthly breakdown" tabIndex={0}>
        <table className="w-full text-sm">
          <caption className="sr-only">Monthly cash flow, in {data.currency}</caption>
          <thead>
            <tr className="border-b text-left text-slate-700">
              <th scope="col" className="p-2">Month</th>
              <th scope="col" className="p-2 text-right">Cash received</th>
              <th scope="col" className="p-2 text-right">Costs paid</th>
              <th scope="col" className="p-2 text-right">Net cash flow</th>
            </tr>
          </thead>
          <tbody>
            {data.entries.map((entry) => (
              <tr key={entry.period} className="border-b text-slate-800">
                <th scope="row" className="whitespace-nowrap p-2 text-left font-medium">
                  {periodLabel(entry.period, true)}{entry.is_partial && <span className="ml-1 text-xs text-slate-600">(month to date)</span>}
                </th>
                <td className="p-2 text-right">{formatCurrency(entry.cash_received, data.currency)}</td>
                <td className="p-2 text-right">{formatCurrency(entry.costs_paid, data.currency)}</td>
                <td className="p-2 text-right">{formatCurrency(entry.net_flow, data.currency)}</td>
              </tr>
            ))}
          </tbody>
          <tfoot className="font-semibold text-slate-900">
            <tr>
              <th scope="row" className="p-2 text-left">Period total</th>
              <td className="p-2 text-right">{formatCurrency(data.total_cash_received, data.currency)}</td>
              <td className="p-2 text-right">{formatCurrency(data.total_costs_paid, data.currency)}</td>
              <td className="p-2 text-right">{formatCurrency(data.net_cash_flow, data.currency)}</td>
            </tr>
          </tfoot>
        </table>
        </div>
      </details>
    </div>
  )
}

export function CashAnalyticsSection() {
  const referenceDate = localDateInputValue()
  const forecast = useQuery({
    queryKey: ['analytics', 'forecast', referenceDate],
    queryFn: () => analyticsApi.forecast({ reference_date: referenceDate }),
  })
  const cashFlow = useQuery({
    queryKey: ['analytics', 'cashFlow', 6, referenceDate],
    queryFn: () => analyticsApi.cashFlow({ months: 6, reference_date: referenceDate }),
  })
  return (
    <div className="cf-analytics-grid">
      <section aria-labelledby="cash-flow-heading" className="cf-dash-panel cf-cash-panel">
        <div className="cf-panel-head">
          <div><p className="cf-eyebrow">In & out</p><h2 id="cash-flow-heading">Cash flow <span>(6 months)</span></h2></div>
          <span className="cf-panel-icon"><Activity size={19} aria-hidden="true" /></span>
        </div>
        {cashFlow.isPending ? (
          <p role="status" className="cf-analytics-state">Loading cash flow…</p>
        ) : cashFlow.isError ? (
          <ReadError subject="cash flow" error={cashFlow.error} retry={() => { void cashFlow.refetch() }} />
        ) : <CashFlow data={cashFlow.data} />}
      </section>
      <section aria-labelledby="receipt-forecast-heading" className="cf-dash-panel cf-forecast">
        <div className="cf-panel-head">
          <div><p className="cf-eyebrow">Look ahead</p><h2 id="receipt-forecast-heading">Receipts forecast</h2><p>Three completed months as inputs</p></div>
          <span className="cf-panel-icon"><ScanLine size={19} aria-hidden="true" /></span>
        </div>
        {forecast.isPending ? (
          <p role="status" className="cf-analytics-state">Loading forecast…</p>
        ) : forecast.isError ? (
          <ReadError subject="forecast" error={forecast.error} retry={() => { void forecast.refetch() }} />
        ) : <Forecast data={forecast.data} />}
      </section>
    </div>
  )
}
