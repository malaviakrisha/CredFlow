import { useRef, useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { X, Loader2 } from 'lucide-react'
import { expensesApi } from '@/api/expenses'
import type { Expense } from '@/types'
import { formatCurrency, localDateInputValue, generateIdempotencyKey } from '@/utils/format'
import { minorUnits } from '@/utils/money'
import { refreshFinancialViews } from '@/utils/financialCache'
import { useAuth } from '@/hooks/useAuth'

interface Props {
  expense: Expense
  onClose: () => void
}

export default function RecordExpensePaymentModal({ expense, onClose }: Props) {
  const qc = useQueryClient()
  const { user } = useAuth()
  const currency = expense.currency ?? user?.default_currency ?? 'INR'

  const [amount, setAmount] = useState(expense.amount_remaining)
  const [paymentDate, setPaymentDate] = useState(localDateInputValue)
  const retry = useRef<{ signature: string; key: string } | null>(null)

  const paymentMutation = useMutation({
    mutationFn: (key: string) => expensesApi.recordPayment(expense.id, amount, paymentDate, key),
    onSuccess: () => {
      void refreshFinancialViews(qc)
      onClose()
    },
  })

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    if (paymentMutation.isPending || isOverpaid || !amtNum || !paymentDate) return
    const signature = JSON.stringify([amount, paymentDate])
    if (retry.current?.signature !== signature) retry.current = { signature, key: generateIdempotencyKey() }
    paymentMutation.mutate(retry.current.key)
  }

  const amtNum = minorUnits(amount) ?? 0n
  const outstandingNum = minorUnits(expense.amount_remaining) ?? 0n
  const isOverpaid = amtNum > outstandingNum

  return (
    <div className="fixed inset-0 bg-black/50 z-50 flex items-center justify-center p-4">
      <div className="bg-white rounded-2xl shadow-xl w-full max-w-md">
        <div className="flex items-center justify-between px-6 py-4 border-b">
          <h3 className="font-semibold text-slate-900">Record Outgoing Cash Disbursement</h3>
          <button onClick={onClose} className="btn-ghost !p-1"><X className="h-4 w-4" /></button>
        </div>

        <form onSubmit={handleSubmit} className="p-6 space-y-4">
          <div className="bg-slate-50 p-4 rounded-lg space-y-1 text-sm">
            <div className="flex justify-between">
              <span className="text-slate-500">Vendor:</span>
              <span className="font-medium text-slate-900">{expense.vendor_name}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Total Incurred:</span>
              <span className="font-medium text-slate-900">{formatCurrency(expense.total_amount, currency)}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Outstanding Balance:</span>
              <span className="font-bold text-orange-600">{formatCurrency(expense.amount_remaining, currency)}</span>
            </div>
          </div>

          <div>
            <label className="label">Disbursed Amount *</label>
            <input
              type="text"
              value={amount}
              onChange={(e) => setAmount(e.target.value)}
              className="input"
              required
            />
            {isOverpaid && (
              <p className="error-text">Disbursement amount cannot exceed outstanding balance</p>
            )}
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

          {paymentMutation.error && (
            <p className="error-text">{(paymentMutation.error as Error).message}</p>
          )}

          <div className="flex gap-3 pt-2">
            <button type="button" onClick={onClose} className="btn-secondary flex-1">Cancel</button>
            <button
              type="submit"
              disabled={paymentMutation.isPending || isOverpaid || !amtNum || !paymentDate}
              className="btn-primary flex-1"
            >
              {paymentMutation.isPending && <Loader2 className="h-4 w-4 animate-spin" />}
              Disburse Cash
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}

