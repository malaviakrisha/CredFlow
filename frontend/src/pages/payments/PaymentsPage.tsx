import { WorkspaceHeader, WorkspaceRecords, WorkspaceState } from '@/components/workspace/Workspace'
import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { CreditCard, RotateCcw } from 'lucide-react'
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
    <div className="workspace-page">
      <WorkspaceHeader section="Cash ledger" title="Payments" description="Review incoming receipts and see how each one was allocated to invoices." icon={CreditCard} />

      {reverseMutation.error ? <p role="alert" className="error-text">{reverseMutation.error.message}</p> : null}
      {selected ? <section className="card rounded-[1.15rem] p-4 sm:p-6 space-y-3" aria-label="Receipt details">
        <div className="flex flex-wrap justify-between items-center gap-2"><h2 className="font-semibold">Receipt allocation details</h2>
          <button type="button" className="btn-secondary" onClick={() => setSelected(null)}>Close details</button></div>
        {detail.isLoading ? <p role="status">Loading receipt…</p> : detail.isError ? <div role="alert">Could not load receipt details. <button type="button" className="btn-secondary" onClick={() => void detail.refetch()}>Try again</button></div> : detail.data ? <>
          <p>Allocated: {formatCurrency(detail.data.allocated_total, detail.data.currency)}; Unallocated: {formatCurrency(detail.data.unallocated_amount, detail.data.currency)}</p>
          <ul>{detail.data.allocations?.map(a => <li key={a.invoice_id}>{a.invoice_number ?? a.invoice_id}: {formatCurrency(a.allocated_amount, detail.data.currency)}</li>)}</ul>
        </> : null}
      </section> : null}
      {isLoading ? (
        <WorkspaceState kind="loading" title="Loading receipts…" />
      ) : isError ? (
        <WorkspaceState kind="error" title="Could not load receipts." description="Check your connection and try again."
          action={<button type="button" className="btn-secondary" onClick={() => void refetch()}>Try again</button>} />
      ) : payments.length === 0 ? (
        <WorkspaceState kind="empty" title="No receipts found." description="Add a record or try another filter." icon={CreditCard} />
      ) : (
        <WorkspaceRecords title="Payments register" meta={payments.length + (payments.length === 1 ? " record" : " records")}>
          <table className="workspace-table" role="table" aria-label="Payments register">
            <thead role="rowgroup" className="bg-slate-50 text-slate-500 text-xs">
              <tr role="row">
                <th role="columnheader" scope="col" className="text-left px-6 py-3 font-medium">Date</th>
                <th role="columnheader" scope="col" className="text-left px-4 py-3 font-medium">Reference #</th>
                <th role="columnheader" scope="col" className="text-left px-4 py-3 font-medium">Method</th>
                <th role="columnheader" scope="col" className="text-right px-4 py-3 font-medium">Amount</th>
                <th role="columnheader" scope="col" className="text-center px-4 py-3 font-medium">Status</th>
                <th role="columnheader" scope="col" className="text-center px-4 py-3 font-medium">Allocations</th>
                <th role="columnheader" scope="col" className="px-4 py-3"><span className="sr-only">Actions</span></th>
              </tr>
            </thead>
            <tbody role="rowgroup" className="divide-y divide-slate-50">
              {payments.map((p) => {
                const isReversed = p.is_reversed
                return (
                  <tr role="row" key={p.id} className="hover:bg-slate-50">
                    <td role="cell" data-label="Received" className="px-6 py-4 text-slate-600">{formatDate(p.payment_date)}</td>
                    <td role="cell" data-label="Reference" className="px-4 py-4 font-medium text-slate-900">
                      {p.reference_number || '—'}
                    </td>
                    <td role="cell" data-label="Method" className="px-4 py-4 text-slate-600 capitalize">
                      {p.payment_method ? p.payment_method.replace('_', ' ') : '—'}
                    </td>
                    <td role="cell" data-label="Amount" className="px-4 py-4 text-right font-semibold text-slate-900">
                      {formatCurrency(p.amount, p.currency ?? currency)}
                    </td>
                    <td role="cell" data-label="Status" className="px-4 py-4 text-center">
                      <span className={isReversed ? 'badge-red' : 'badge-positive'}>
                        {isReversed ? 'Reversed' : 'Completed'}
                      </span>
                    </td>
                    <td role="cell" data-label="Allocations" className="px-4 py-4 text-center text-slate-500">
                      <button className="btn-ghost !text-xs" onClick={() => setSelected(p.id)}>View details</button>
                    </td>
                    <td role="cell" data-label="Action" className="px-4 py-4 text-right">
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
        </WorkspaceRecords>
      )}
    </div>
  )
}

