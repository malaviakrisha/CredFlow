import { useQuery } from '@tanstack/react-query'
import { Lightbulb } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { analyticsApi } from '@/api/analytics'
import { getApiErrorMessage } from '@/api/client'
import type { CashFlowData, ForecastResponse } from '@/types'
import { formatCurrency, formatDate, localDateInputValue } from '@/utils/format'

function ReadError({ subject, error, retry }: { subject: string; error: unknown; retry: () => void }) {
  return (
    <div role="alert" className="mt-3 rounded-md border border-rose-300 bg-white p-3 text-sm text-rose-800">
      <p>{getApiErrorMessage(error, `Could not load ${subject}.`)}</p>
      <button type="button" className="mt-2 font-semibold underline" onClick={retry}>Retry {subject}</button>
    </div>
  )
}

export function FinancialInsightsSection() {
  const referenceDate = localDateInputValue()
  const query = useQuery({
    queryKey: ['analytics', 'insights', referenceDate],
    queryFn: () => analyticsApi.insights({ reference_date: referenceDate }),
  })
  if (query.isPending) return <p role="status" className="text-sm text-slate-700">Loading financial insights…</p>
  if (query.isError) return <ReadError subject="insights" error={query.error} retry={() => { void query.refetch() }} />
  const { insights, total_insights, as_of_date } = query.data
  return (
    <section aria-labelledby="financial-insights-heading" className="space-y-3">
      <h2 id="financial-insights-heading" className="flex items-center gap-2 text-sm font-semibold text-slate-900">
        <Lightbulb aria-hidden="true" className="h-4 w-4 text-amber-600" />
        Financial insights ({total_insights})
      </h2>
      <p className="text-xs text-slate-600">Based on records through {formatDate(as_of_date)}.</p>
      {insights.length === 0 ? (
        <p className="text-sm text-slate-700">No alerts from the records in this workspace.</p>
      ) : (
        <ul className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {insights.map((insight) => (
            <li key={insight.id} className="card border-l-4 border-l-amber-500 p-4">
              <p className="mb-2 text-xs font-medium uppercase text-slate-600">{insight.severity}</p>
              <h3 className="font-semibold text-slate-900">{insight.title}</h3>
              <p className="mt-1 text-sm text-slate-700">{insight.message}</p>
              <p className="mt-2 text-sm text-slate-800">{insight.action_suggestion}</p>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

function Forecast({ data }: { data: ForecastResponse }) {
  return (
    <div className="space-y-3">
      <p className="text-sm text-slate-200">{data.message}</p>
      {data.has_sufficient_data ? (
        <>
          <p className="text-2xl font-semibold text-white">
            {formatCurrency(data.predicted_receipts, data.currency)}
            <span className="ml-2 text-sm font-normal text-slate-200">estimated receipts for {data.target_period}</span>
          </p>
          {data.variability_low !== null && data.variability_high !== null && (
            <p className="text-sm text-slate-200">
              Historical variability band: {formatCurrency(data.variability_low, data.currency)} to{' '}
              {formatCurrency(data.variability_high, data.currency)}. This is not a guaranteed range.
            </p>
          )}
        </>
      ) : (
        <p className="font-medium text-amber-200">Not enough history to estimate {data.target_period}.</p>
      )}
      <dl className="grid grid-cols-1 gap-2 sm:grid-cols-3" aria-label="Forecast inputs">
        {data.required_periods.map((month) => {
          const entry = data.monthly_history.find((item) => item.period === month)
          return (
            <div key={month} className="rounded-md border border-slate-600 p-2">
              <dt className="text-xs text-slate-200">{month}</dt>
              <dd className="text-sm text-white">{entry ? formatCurrency(entry.amount, data.currency) : 'Not tracked'}</dd>
            </div>
          )
        })}
      </dl>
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
    <div className="space-y-4">
      <p className="text-sm text-slate-700">
        {formatDate(data.period_start)} to {formatDate(data.as_of_date)} · {data.currency}
      </p>
      {hasActivity ? (
        <div aria-hidden="true">
          <ResponsiveContainer width="100%" height={260}>
            <BarChart data={points} barCategoryGap="22%">
              <CartesianGrid strokeDasharray="3 3" stroke="#cbd5e1" />
              <XAxis dataKey="period" tick={{ fontSize: 11, fill: '#334155' }} />
              <YAxis tick={{ fontSize: 11, fill: '#334155' }} width={70}
                tickFormatter={(value: number) => new Intl.NumberFormat('en-IN', { notation: 'compact' }).format(value)} />
              <Tooltip formatter={(value: number, label: string) => [formatCurrency(value, data.currency), label]} />
              <Legend />
              <Bar dataKey="Cash received" fill="#15803d" isAnimationActive={false} />
              <Bar dataKey="Costs paid" fill="#c2410c" isAnimationActive={false} />
              <Bar dataKey="Net cash flow" fill="#0369a1" isAnimationActive={false} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      ) : (
        <p className="rounded border border-slate-200 p-3 text-sm text-slate-700">No cash was recorded in this period.</p>
      )}
      <div className="overflow-x-auto">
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
                  {entry.period}{entry.is_partial && <span className="ml-1 text-xs text-slate-600">(month to date)</span>}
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
    <>
      <section aria-labelledby="receipt-forecast-heading" className="rounded-xl bg-slate-900 p-6 text-white">
        <h2 id="receipt-forecast-heading" className="mb-3 text-base font-semibold">Three-month receipts forecast</h2>
        {forecast.isPending ? (
          <p role="status">Loading forecast…</p>
        ) : forecast.isError ? (
          <ReadError subject="forecast" error={forecast.error} retry={() => { void forecast.refetch() }} />
        ) : (
          <Forecast data={forecast.data} />
        )}
      </section>
      <section aria-labelledby="cash-flow-heading" className="card p-6">
        <h2 id="cash-flow-heading" className="mb-3 text-base font-semibold text-slate-900">Cash flow (6 months)</h2>
        {cashFlow.isPending ? (
          <p role="status">Loading cash flow…</p>
        ) : cashFlow.isError ? (
          <ReadError subject="cash flow" error={cashFlow.error} retry={() => { void cashFlow.refetch() }} />
        ) : (
          <CashFlow data={cashFlow.data} />
        )}
      </section>
    </>
  )
}
