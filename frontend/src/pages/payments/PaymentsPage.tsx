import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { CreditCard, RotateCcw, Loader2 } from 'lucide-react'
import { paymentsApi } from '@/api/payments'
import type { Payment } from '@/types'
import { formatCurrency, formatDate } from '@/utils/format'
import { refreshFinancialViews } from '@/utils/financialCache'
import { useAuth } from '@/hooks/useAuth'

export default function PaymentsPage() {
  const qc = useQueryClient()
  const [selected, setSelected] = useState<string | null>(null)
  const detail = useQuery({ queryKey: ['payments', selected], queryFn: () => paymentsApi.get(selected!), enabled: !!selected })
  const { user } = useAuth()
  const currency = user?.default_currency ?? 'INR'

  const { data: payments = [], isLoading, isError, refetch } = useQuery({
    queryKey: ['payments'],
    queryFn: () => paymentsApi.list(),
  })

  const reverseMutation = useMutation({
    mutationFn: (id: string) => paymentsApi.reverse(id),
    onSuccess: () => {
      void refreshFinancialViews(qc)
    },
  })

  const handleReverse = (p: Payment) => {
    if (confirm(`Are you sure you want to reverse payment of ${formatCurrency(p.amount, p.currency ?? currency)}? Use this only to correct a recording error. It does not send a refund.`)) {
      reverseMutation.mutate(p.id)
    }
  }

  return (
    <div className="p-8 space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Payments</h1>
          <p className="text-slate-500 text-sm mt-1">
            Incoming client payment transactions & invoice allocation audit
          </p>
        </div>
      </div>

      {reverseMutation.error ? <p role="alert" className="error-text">{reverseMutation.error.message}</p> : null}
      {selected ? <section className="card p-5 space-y-2" aria-label="Receipt details">
        <button className="btn-secondary" onClick={() => setSelected(null)}>Close details</button>
        {detail.isLoading ? <p>Loading receipt…</p> : detail.isError ? <p role="alert">Could not load receipt details.</p> : detail.data ? <>
          <p>Allocated: {formatCurrency(detail.data.allocated_total, detail.data.currency)}; Unallocated: {formatCurrency(detail.data.unallocated_amount, detail.data.currency)}</p>
          <ul>{detail.data.allocations?.map(a => <li key={a.invoice_id}>{a.invoice_number ?? a.invoice_id}: {formatCurrency(a.allocated_amount, detail.data.currency)}</li>)}</ul>
        </> : null}
      </section> : null}
      {isLoading ? (
        <div className="flex justify-center py-16">
          <Loader2 className="h-8 w-8 animate-spin text-brand-600" />
        </div>
      ) : isError ? (
        <div className="card p-5" role="alert">Could not load receipts. <button onClick={() => void refetch()}>Retry</button></div>
      ) : payments.length === 0 ? (
        <div className="card py-16 flex flex-col items-center text-slate-400 gap-3">
          <CreditCard className="h-12 w-12 opacity-30" />
          <p className="text-sm">No incoming payments recorded yet.</p>
        </div>
      ) : (
        <div className="card overflow-hidden">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-slate-500 text-xs">
              <tr>
                <th className="text-left px-6 py-3 font-medium">Date</th>
                <th className="text-left px-4 py-3 font-medium">Reference #</th>
                <th className="text-left px-4 py-3 font-medium">Method</th>
                <th className="text-right px-4 py-3 font-medium">Amount</th>
                <th className="text-center px-4 py-3 font-medium">Status</th>
                <th className="text-center px-4 py-3 font-medium">Allocations</th>
                <th className="px-4 py-3"></th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-50">
              {payments.map((p) => {
                const isReversed = p.is_reversed
                return (
                  <tr key={p.id} className="hover:bg-slate-50">
                    <td className="px-6 py-4 text-slate-600">{formatDate(p.payment_date)}</td>
                    <td className="px-4 py-4 font-medium text-slate-900">
                      {p.reference_number || '—'}
                    </td>
                    <td className="px-4 py-4 text-slate-600 capitalize">
                      {p.payment_method ? p.payment_method.replace('_', ' ') : '—'}
                    </td>
                    <td className="px-4 py-4 text-right font-semibold text-slate-900">
                      {formatCurrency(p.amount, p.currency ?? currency)}
                    </td>
                    <td className="px-4 py-4 text-center">
                      <span className={isReversed ? 'badge-red' : 'badge-green'}>
                        {isReversed ? 'Reversed' : 'Completed'}
                      </span>
                    </td>
                    <td className="px-4 py-4 text-center text-slate-500">
                      <button className="btn-ghost !text-xs" onClick={() => setSelected(p.id)}>View details</button>
                    </td>
                    <td className="px-4 py-4 text-right">
                      {!isReversed && (
                        <button
                          onClick={() => handleReverse(p)}
                          disabled={reverseMutation.isPending}
                          className="btn-ghost !py-1 !text-xs text-red-600 hover:text-red-700"
                          title="Reverse Payment"
                        >
                          <RotateCcw className="h-3.5 w-3.5 mr-1" /> Reverse
                        </button>
                      )}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}

