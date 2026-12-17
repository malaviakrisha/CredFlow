import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { X, Loader2 } from 'lucide-react'
import { invoicesApi } from '@/api/invoices'
import { paymentsApi } from '@/api/payments'
import type { Invoice, PaymentAllocation } from '@/types'
import { formatCurrency, generateIdempotencyKey } from '@/utils/format'
import { useAuth } from '@/hooks/useAuth'

interface Props {
  invoice: Invoice // The invoice that triggered "Record Payment"
  onClose: () => void
}

export default function RecordPaymentModal({ invoice, onClose }: Props) {
  const qc = useQueryClient()
  const { user } = useAuth()
  const currency = invoice.currency ?? user?.default_currency ?? 'INR'

  // Fetch all outstanding invoices for allocation
  const { data: allInvoices = [] } = useQuery({
    queryKey: ['invoices', { status: 'all' }],
    queryFn: () => invoicesApi.list(),
  })

  const outstanding = allInvoices.filter(
    (inv) => inv.status !== 'paid' && inv.status !== 'cancelled' && parseFloat(inv.amount_outstanding) > 0,
  )

  const [paymentAmount, setPaymentAmount] = useState(invoice.amount_outstanding)
  const [paymentDate, setPaymentDate] = useState(new Date().toISOString().split('T')[0])
  const [paymentMethod, setPaymentMethod] = useState('bank_transfer')
  const [referenceNumber, setReferenceNumber] = useState('')
  const [allocations, setAllocations] = useState<Record<string, string>>({
    [invoice.id]: invoice.amount_outstanding,
  })

  const createMutation = useMutation({
    mutationFn: paymentsApi.create,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['invoices'] })
      qc.invalidateQueries({ queryKey: ['payments'] })
      qc.invalidateQueries({ queryKey: ['analytics'] })
      onClose()
    },
  })

  const allocationList: PaymentAllocation[] = Object.entries(allocations)
    .filter(([, v]) => parseFloat(v) > 0)
    .map(([invoice_id, allocated_amount]) => ({ invoice_id, allocated_amount }))

  const totalAllocated = allocationList.reduce(
    (sum, a) => sum + parseFloat(a.allocated_amount),
    0,
  )

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    createMutation.mutate({
      client_id: invoice.client_id ?? undefined,
      amount: paymentAmount,
      payment_date: paymentDate,
      payment_method: paymentMethod,
      reference_number: referenceNumber || undefined,
      idempotency_key: generateIdempotencyKey(),
      allocations: allocationList,
    })
  }

  const paymentAmountNum = parseFloat(paymentAmount) || 0
  const isOverAllocated = totalAllocated > paymentAmountNum + 0.001

  return (
    <div className="fixed inset-0 bg-black/50 z-50 flex items-center justify-center p-4">
      <div className="bg-white rounded-2xl shadow-xl w-full max-w-lg max-h-[90vh] overflow-y-auto">
        <div className="sticky top-0 bg-white flex items-center justify-between px-6 py-4 border-b">
          <h3 className="font-semibold text-slate-900">Record Payment</h3>
          <button onClick={onClose} className="btn-ghost !p-1"><X className="h-4 w-4" /></button>
        </div>

        <form onSubmit={handleSubmit} className="p-6 space-y-5">
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="label">Payment Amount *</label>
              <input
                type="text"
                value={paymentAmount}
                onChange={(e) => setPaymentAmount(e.target.value)}
                className="input"
                placeholder="0.00"
                required
              />
            </div>
            <div>
              <label className="label">Payment Date *</label>
              <input
                type="date"
                value={paymentDate}
                onChange={(e) => setPaymentDate(e.target.value)}
                className="input"
                required
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="label">Payment Method</label>
              <select
                value={paymentMethod}
                onChange={(e) => setPaymentMethod(e.target.value)}
                className="input"
              >
                {['bank_transfer', 'upi', 'cash', 'cheque', 'credit_card', 'other'].map((m) => (
                  <option key={m} value={m}>{m.replace('_', ' ').toUpperCase()}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="label">Reference Number</label>
              <input
                type="text"
                value={referenceNumber}
                onChange={(e) => setReferenceNumber(e.target.value)}
                className="input"
                placeholder="TXN123456"
              />
            </div>
          </div>

          {/* Invoice allocation */}
          <div>
            <div className="flex items-center justify-between mb-2">
              <label className="label mb-0">Allocate to Invoices</label>
              <span
                className={`text-xs font-medium ${isOverAllocated ? 'text-red-600' : 'text-slate-500'}`}
              >
                Allocated: {formatCurrency(totalAllocated.toFixed(2), currency)} / {formatCurrency(paymentAmount || '0', currency)}
              </span>
            </div>
            <div className="border border-slate-200 rounded-lg divide-y divide-slate-100 max-h-48 overflow-y-auto">
              {outstanding.map((inv) => (
                <div key={inv.id} className="flex items-center gap-3 px-4 py-3">
                  <input
                    type="checkbox"
                    checked={!!allocations[inv.id]}
                    onChange={(e) => {
                      if (e.target.checked) {
                        setAllocations((prev) => ({
                          ...prev,
                          [inv.id]: inv.amount_outstanding,
                        }))
                      } else {
                        setAllocations((prev) => {
                          const next = { ...prev }
                          delete next[inv.id]
                          return next
                        })
                      }
                    }}
                    className="h-4 w-4 rounded border-slate-300 text-brand-600"
                  />
                  <div className="flex-1 min-w-0">
                    <p className="text-sm font-medium text-slate-900 truncate">
                      {inv.invoice_number}
                    </p>
                    <p className="text-xs text-slate-500">
                      Outstanding: {formatCurrency(inv.amount_outstanding, inv.currency ?? currency)}
                    </p>
                  </div>
                  {allocations[inv.id] !== undefined && (
                    <input
                      type="text"
                      value={allocations[inv.id]}
                      onChange={(e) =>
                        setAllocations((prev) => ({ ...prev, [inv.id]: e.target.value }))
                      }
                      className="input w-28 !py-1 text-right text-sm"
                    />
                  )}
                </div>
              ))}
              {outstanding.length === 0 && (
                <div className="px-4 py-4 text-sm text-slate-400 text-center">
                  No outstanding invoices
                </div>
              )}
            </div>
            {isOverAllocated && (
              <p className="error-text">Allocated amount exceeds payment amount</p>
            )}
          </div>

          {createMutation.error && (
            <div className="bg-red-50 border border-red-200 rounded-lg p-3">
              <p className="text-sm text-red-700">{(createMutation.error as Error).message}</p>
            </div>
          )}

          <div className="flex gap-3 pt-2">
            <button type="button" onClick={onClose} className="btn-secondary flex-1">Cancel</button>
            <button
              type="submit"
              disabled={createMutation.isPending || isOverAllocated}
              className="btn-primary flex-1"
            >
              {createMutation.isPending && <Loader2 className="h-4 w-4 animate-spin" />}
              Record Payment
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}

