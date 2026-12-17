import { WorkspaceHeader, WorkspaceRecords, WorkspaceState, WorkspaceDialog } from '@/components/workspace/Workspace'
import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { useForm, useFieldArray } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { Plus, Receipt, Loader2, Trash2 } from 'lucide-react'
import { expensesApi } from '@/api/expenses'
import { projectsApi } from '@/api/projects'
import type { Expense, ExpenseCategory, ExpenseStatus, ExpenseCreate } from '@/types'
import { formatCurrency, formatDate, localDateInputValue } from '@/utils/format'
import { minorUnits } from '@/utils/money'
import { refreshFinancialViews } from '@/utils/financialCache'
import { useAuth } from '@/hooks/useAuth'
import RecordExpensePaymentModal from './RecordExpensePaymentModal'

const CATEGORIES: { label: string; value: ExpenseCategory }[] = [
  { label: 'Subcontractor', value: 'subcontractor' },
  { label: 'Software License', value: 'software_license' },
  { label: 'Cloud / Hosting', value: 'hosting_cloud' },
  { label: 'Marketing', value: 'marketing' },
  { label: 'Equipment', value: 'equipment' },
  { label: 'Travel', value: 'travel' },
  { label: 'Office Supplies', value: 'office_supplies' },
  { label: 'Other', value: 'other' },
]

const STATUS_MAP: Record<ExpenseStatus, { label: string; cls: string }> = {
  incurred: { label: 'Unpaid', cls: 'badge-red' },
  cancelled: { label: 'Cancelled', cls: 'badge-slate' },
  partially_paid: { label: 'Partial', cls: 'badge-yellow' },
  paid: { label: 'Paid', cls: 'badge-positive' },
}

const expenseSchema = z.object({
  vendor_name: z.string().min(1, 'Vendor name is required'),
  category: z.enum([
    'subcontractor',
    'software_license',
    'hosting_cloud',
    'marketing',
    'equipment',
    'travel',
    'office_supplies',
    'other',
  ]),
  description: z.string().optional(),
  total_amount: z.string().regex(/^\d+(\.\d{1,2})?$/, 'Valid amount required'),
  incurred_date: z.string().min(1, 'Incurred date required'),
  currency: z.string().default('INR'),
  project_allocations: z.array(
    z.object({
      project_id: z.string().min(1, 'Select a project'),
      allocated_amount: z.string().regex(/^\d+(\.\d{1,2})?$/, 'Valid amount'),
    }),
  ).optional(),
})
type ExpenseForm = z.infer<typeof expenseSchema>

function CreateExpenseModal({ onClose }: { onClose: () => void }) {
  const qc = useQueryClient()
  const { user } = useAuth()

  const { data: projects = [] } = useQuery({
    queryKey: ['projects'],
    queryFn: () => projectsApi.list(),
  })

  const {
    register,
    handleSubmit,
    control,
    watch,
    formState: { errors },
  } = useForm<ExpenseForm>({
    resolver: zodResolver(expenseSchema),
    defaultValues: {
      category: 'software_license',
      currency: user?.default_currency ?? 'INR',
      incurred_date: localDateInputValue(),
      project_allocations: [],
    },
  })

  const { fields, append, remove } = useFieldArray({
    control,
    name: 'project_allocations',
  })

  const createMutation = useMutation({
    mutationFn: (data: ExpenseCreate) => expensesApi.create(data),
    onSuccess: () => {
      void refreshFinancialViews(qc)
      onClose()
    },
  })

  const totalAmount = watch('total_amount')
  const allocations = watch('project_allocations') || []
  const totalAllocated = allocations.reduce((sum, a) => sum + (minorUnits(a.allocated_amount) ?? 0n), 0n)
  const isOverAllocated = totalAllocated > (minorUnits(totalAmount) ?? 0n)

  const onSubmit = (data: ExpenseForm) => {
    if (isOverAllocated || (minorUnits(data.total_amount) ?? 0n) <= 0n) return
    createMutation.mutate({
      vendor_name: data.vendor_name, category: data.category, description: data.description,
      total_amount: data.total_amount, incurred_date: data.incurred_date, currency: data.currency,
      allocations: data.project_allocations?.filter(
        (a) => a.project_id && (minorUnits(a.allocated_amount) ?? 0n) > 0n,
      ),
    })
  }

  return (
    <WorkspaceDialog title="Record Expense" onClose={onClose} size="medium" busy={createMutation.isPending}>
        <form onSubmit={handleSubmit(onSubmit)} className="p-6 space-y-4">
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="label" htmlFor="expenses-vendor_name">Vendor Name *</label>
              <input id="expenses-vendor_name" {...register('vendor_name')} className="input" placeholder="AWS, Figma, Upwork" />
              {errors.vendor_name && <p className="error-text">{errors.vendor_name.message}</p>}
            </div>
            <div>
              <label className="label" htmlFor="expenses-category">Category *</label>
              <select id="expenses-category" {...register('category')} className="input">
                {CATEGORIES.map((c) => (
                  <option key={c.value} value={c.value}>{c.label}</option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="label" htmlFor="expenses-total_amount">Total Amount *</label>
              <input id="expenses-total_amount" {...register('total_amount')} className="input" placeholder="12000.00" />
              {errors.total_amount && <p className="error-text">{errors.total_amount.message}</p>}
            </div>
            <div>
              <label className="label" htmlFor="expenses-currency">Currency</label>
              <input id="expenses-currency" {...register('currency')} readOnly className="input" aria-label="Workspace currency" />
            </div>
          </div>

          <div>
            <label className="label" htmlFor="expenses-incurred_date">Incurred Date *</label>
            <input id="expenses-incurred_date" {...register('incurred_date')} type="date" className="input" />
            {errors.incurred_date && <p className="error-text">{errors.incurred_date.message}</p>}
          </div>

          <div>
            <label className="label" htmlFor="expenses-description">Description / Notes</label>
            <textarea id="expenses-description" {...register('description')} className="input" rows={2} placeholder="Purpose of this expense…" />
          </div>

          {/* Project Cost Attribution */}
          <div className="pt-2 border-t">
            <div className="flex items-center justify-between mb-2">
              <div>
                <label className="label mb-0">Project Cost Allocation</label>
                <p className="text-xs text-slate-400">Split costs across client projects</p>
              </div>
              <button
                type="button"
                onClick={() => append({ project_id: '', allocated_amount: '' })}
                className="btn-ghost text-xs !py-1"
              >
                <Plus className="h-3 w-3" /> Add Split
              </button>
            </div>

            {fields.map((field, idx) => (
              <div key={field.id} className="flex gap-2 items-center mb-2">
                <select
                  {...register(`project_allocations.${idx}.project_id`)}
                  className="input flex-1 !py-1 text-xs"
                >
                  <option value="">Select project…</option>
                  {projects.map((p) => (
                    <option key={p.id} value={p.id}>{p.name}</option>
                  ))}
                </select>
                <input
                  {...register(`project_allocations.${idx}.allocated_amount`)}
                  placeholder="Amount"
                  className="input w-28 !py-1 text-xs text-right"
                />
                <button
                  type="button"
                  onClick={() => remove(idx)}
                  className="btn-ghost !p-1 text-slate-400 hover:text-red-500"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            ))}
            {isOverAllocated && (
              <p className="error-text">Total project allocations exceed expense total</p>
            )}
          </div>

          {createMutation.error && (
            <p className="error-text">{(createMutation.error as Error).message}</p>
          )}

          <div className="flex gap-3 pt-2">
            <button type="button" onClick={onClose} className="btn-secondary flex-1">Cancel</button>
            <button
              type="submit"
              disabled={createMutation.isPending || isOverAllocated || (minorUnits(totalAmount) ?? 0n) <= 0n}
              className="btn-primary flex-1"
            >
              {createMutation.isPending && <Loader2 className="h-4 w-4 animate-spin" />}
              Save Expense
            </button>
          </div>
        </form>
    </WorkspaceDialog>
  )
}

export default function ExpensesPage() {
  const [createOpen, setCreateOpen] = useState(false)
  const [paymentExpense, setPaymentExpense] = useState<Expense | null>(null)
  const [categoryFilter, setCategoryFilter] = useState<string>('all')
  const { user } = useAuth()
  const currency = user?.default_currency ?? 'INR'

  const { data: expenses = [], isLoading, isError, refetch } = useQuery({
    queryKey: ['expenses', { category: categoryFilter }],
    queryFn: () =>
      expensesApi.list(categoryFilter !== 'all' ? { category: categoryFilter } : undefined),
  })

  return (
    <div className="workspace-page">
      <WorkspaceHeader section="Costs & disbursements" title="Expenses" description="See what your business has spent, what has been paid, and what is still due." icon={Receipt} action={<button onClick={() => setCreateOpen(true)} className="btn-primary">           <Plus className="h-4 w-4" /> Record Expense         </button>} />

      {/* Filter */}
      <div className="workspace-toolbar" aria-label="Expense category filter">
        <button
          onClick={() => setCategoryFilter('all')} aria-pressed={categoryFilter === 'all'}
          className={categoryFilter === 'all' ? 'btn-primary !py-1.5 !text-xs' : 'btn-secondary !py-1.5 !text-xs'}
        >
          All
        </button>
        {CATEGORIES.map((c) => (
          <button
            key={c.value}
            onClick={() => setCategoryFilter(c.value)} aria-pressed={categoryFilter === c.value}
            className={categoryFilter === c.value ? 'btn-primary !py-1.5 !text-xs' : 'btn-secondary !py-1.5 !text-xs'}
          >
            {c.label}
          </button>
        ))}
      </div>

      {isLoading ? (
        <WorkspaceState kind="loading" title="Loading expenses…" />
      ) : isError ? (
        <WorkspaceState kind="error" title="Could not load expenses." description="Check your connection and try again."
          action={<button type="button" className="btn-secondary" onClick={() => void refetch()}>Try again</button>} />
      ) : expenses.length === 0 ? (
        <WorkspaceState kind="empty" title="No expenses found." description="Add a record or try another filter." icon={Receipt} />
      ) : (
        <WorkspaceRecords title="Expenses register" meta={expenses.length + (expenses.length === 1 ? " record" : " records")}>
          <table className="workspace-table" role="table" aria-label="Expenses register">
            <thead role="rowgroup" className="bg-slate-50 text-slate-500 text-xs">
              <tr role="row">
                <th role="columnheader" scope="col" className="text-left px-6 py-3 font-medium">Incurred Date</th>
                <th role="columnheader" scope="col" className="text-left px-4 py-3 font-medium">Vendor</th>
                <th role="columnheader" scope="col" className="text-left px-4 py-3 font-medium">Category</th>
                <th role="columnheader" scope="col" className="text-right px-4 py-3 font-medium">Total Cost</th>
                <th role="columnheader" scope="col" className="text-right px-4 py-3 font-medium">Paid</th>
                <th role="columnheader" scope="col" className="text-right px-4 py-3 font-medium">Outstanding</th>
                <th role="columnheader" scope="col" className="text-center px-4 py-3 font-medium">Status</th>
                <th role="columnheader" scope="col" className="px-4 py-3"><span className="sr-only">Actions</span></th>
              </tr>
            </thead>
            <tbody role="rowgroup" className="divide-y divide-slate-50">
              {expenses.map((exp) => {
                const st = STATUS_MAP[exp.derived_status.toLowerCase() as ExpenseStatus]
                return (
                  <tr role="row" key={exp.id} className="hover:bg-slate-50">
                    <td role="cell" data-label="Incurred" className="px-6 py-4 text-slate-600">{formatDate(exp.incurred_date)}</td>
                    <td role="cell" data-label="Vendor" className="px-4 py-4 font-medium text-slate-900">{exp.vendor_name}</td>
                    <td role="cell" data-label="Category" className="px-4 py-4 text-slate-600 capitalize">
                      {exp.category.replace('_', ' ')}
                    </td>
                    <td role="cell" data-label="Total cost" className="px-4 py-4 text-right font-semibold text-slate-900">
                      {formatCurrency(exp.total_amount, exp.currency ?? currency)}
                    </td>
                    <td role="cell" data-label="Paid" className="px-4 py-4 text-right text-slate-700">
                      {formatCurrency(exp.paid_total, exp.currency ?? currency)}
                    </td>
                    <td role="cell" data-label="Outstanding" className="px-4 py-4 text-right text-slate-700">
                      {formatCurrency(exp.amount_remaining, exp.currency ?? currency)}
                    </td>
                    <td role="cell" data-label="Status" className="px-4 py-4 text-center">
                      <span className={st?.cls ?? 'badge-slate'}>{st?.label ?? exp.status}</span>
                    </td>
                    <td role="cell" data-label="Action" className="px-4 py-4 text-right">
                      {exp.status !== 'cancelled' && (minorUnits(exp.amount_remaining) ?? 0n) > 0n && (
                        <button
                          onClick={() => setPaymentExpense(exp)}
                          className="btn-secondary !py-1 !text-xs"
                        >
                          Disburse Cash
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

      {createOpen && <CreateExpenseModal onClose={() => setCreateOpen(false)} />}
      {paymentExpense && (
        <RecordExpensePaymentModal
          expense={paymentExpense}
          onClose={() => setPaymentExpense(null)}
        />
      )}
    </div>
  )
}

