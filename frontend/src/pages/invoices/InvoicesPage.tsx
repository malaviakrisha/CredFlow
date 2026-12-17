import { WorkspaceHeader, WorkspaceRecords, WorkspaceState, WorkspaceDialog } from '@/components/workspace/Workspace'
import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { useForm, useFieldArray } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { Plus, FileText, Loader2, Trash2 } from 'lucide-react'
import { invoicesApi } from '@/api/invoices'
import { clientsApi } from '@/api/clients'
import { projectsApi } from '@/api/projects'
import type { Invoice, InvoiceStatus } from '@/types'
import { formatCurrency, formatDate } from '@/utils/format'
import { decimalMoney, invoiceLineMinor, minorUnits } from '@/utils/money'
import { refreshFinancialViews } from '@/utils/financialCache'
import { useAuth } from '@/hooks/useAuth'
import RecordPaymentModal from './RecordPaymentModal'

// ─── Status badge helper ──────────────────────────────────────
const STATUS_MAP: Record<InvoiceStatus, { label: string; cls: string }> = {
  issued: { label: 'Issued', cls: 'badge-blue' },
  partially_paid: { label: 'Partial', cls: 'badge-yellow' },
  paid: { label: 'Paid', cls: 'badge-positive' },
  overdue: { label: 'Overdue', cls: 'badge-red' },
  cancelled: { label: 'Cancelled', cls: 'badge-slate' },
  draft: { label: 'Draft', cls: 'badge-slate' },
  disputed: { label: 'Disputed', cls: 'badge-yellow' },
  written_off: { label: 'Written off', cls: 'badge-slate' },
}

// ─── Create Invoice Schema ────────────────────────────────────
const lineItemSchema = z.object({
  description: z.string().min(1, 'Required'),
  quantity: z.string().regex(/^\d{1,8}(\.\d{1,2})?$/, 'Quantity has at most two decimals').refine(v => (minorUnits(v) ?? 0n) > 0n, 'Quantity must be positive'),
  unit_price: z.string().regex(/^\d+(\.\d{1,2})?$/, 'Amount required'),
})

const invoiceSchema = z.object({
  invoice_number: z.string().min(1, 'Invoice number is required'),
  client_id: z.string().optional(),
  project_id: z.string().min(1, 'Select a project'),
  issue_date: z.string().min(1, 'Issue date required'),
  due_date: z.string().min(1, 'Due date required'),
  currency: z.string().default('INR'),
  notes: z.string().optional(),
  line_items: z.array(lineItemSchema).min(1, 'At least one line item required'),
})
type InvoiceForm = z.infer<typeof invoiceSchema>

// ─── Create Invoice Modal ─────────────────────────────────────
function CreateInvoiceModal({ onClose }: { onClose: () => void }) {
  const qc = useQueryClient()
  const { user } = useAuth()

  const { data: clients = [] } = useQuery({
    queryKey: ['clients', { showArchived: false }],
    queryFn: () => clientsApi.list(false),
  })
  const { data: projects = [] } = useQuery({
    queryKey: ['projects'],
    queryFn: () => projectsApi.list(),
  })

  const {
    register,
    handleSubmit,
    control,
    watch,
    setValue,
    formState: { errors },
  } = useForm<InvoiceForm>({
    resolver: zodResolver(invoiceSchema),
    defaultValues: {
      invoice_number: `INV-${Date.now().toString().slice(-6)}`,
      currency: user?.default_currency ?? 'INR',
      line_items: [{ description: '', quantity: '1', unit_price: '' }],
    },
  })

  const { fields, append, remove } = useFieldArray({ control, name: 'line_items' })

  const createMutation = useMutation({
    mutationFn: invoicesApi.create,
    onSuccess: () => { void refreshFinancialViews(qc); onClose() },
  })

  // Live total preview
  const selectedClient = watch('client_id')
  const workspaceCurrency = user?.default_currency ?? 'INR'
  const lineItems = watch('line_items')
  const previewTotal = lineItems.reduce((sum, item) => sum + invoiceLineMinor(item.quantity, item.unit_price), 0n)

  const onSubmit = (data: InvoiceForm) => {
    if (!data.project_id) {
      alert('Please select a project for this invoice.')
      return
    }
    const payload = {
      project_id: data.project_id,
      invoice_number: data.invoice_number,
      issue_date: data.issue_date,
      due_date: data.due_date,
      currency: data.currency,
      notes: data.notes || undefined,
      items: data.line_items.map((li) => ({
        description: li.description,
        quantity: li.quantity,
        unit_price: li.unit_price,
        tax_rate: '0.00',
      })),
    }
    createMutation.mutate(payload)
  }

  return (
    <WorkspaceDialog title="New Invoice" onClose={onClose} size="large" busy={createMutation.isPending}>
        <form onSubmit={handleSubmit(onSubmit)} className="p-6 space-y-5">
          {/* Basic info */}
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="label" htmlFor="invoices-invoice_number">Invoice Number *</label>
              <input id="invoices-invoice_number" {...register('invoice_number')} className="input" />
              {errors.invoice_number && <p className="error-text">{errors.invoice_number.message}</p>}
            </div>
            <div>
              <label className="label" htmlFor="invoices-currency">Currency</label>
              <input id="invoices-currency" {...register('currency')} readOnly className="input" aria-label="Workspace currency" />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="label">Client</label>
              <select {...register('client_id', { onChange: () => setValue('project_id', '') })} className="input">
                <option value="">None</option>
                {clients.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </select>
            </div>
            <div>
              <label className="label" htmlFor="invoices-project_id">Project</label>
              <select id="invoices-project_id" {...register('project_id')} className="input">
                <option value="">None</option>
                {projects.filter(p => p.currency === workspaceCurrency && (!selectedClient || p.client_id === selectedClient)).map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
              </select>
              {errors.project_id && <p className="error-text">{errors.project_id.message}</p>}
            </div>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="label" htmlFor="invoices-issue_date">Issue Date *</label>
              <input id="invoices-issue_date" {...register('issue_date')} type="date" className="input" />
              {errors.issue_date && <p className="error-text">{errors.issue_date.message}</p>}
            </div>
            <div>
              <label className="label" htmlFor="invoices-due_date">Due Date *</label>
              <input id="invoices-due_date" {...register('due_date')} type="date" className="input" />
              {errors.due_date && <p className="error-text">{errors.due_date.message}</p>}
            </div>
          </div>

          {/* Line Items */}
          <div>
            <div className="flex items-center justify-between mb-2">
              <label className="label mb-0">Line Items *</label>
              <button
                type="button"
                onClick={() => append({ description: '', quantity: '1', unit_price: '' })}
                className="btn-ghost text-xs !py-1"
              >
                <Plus className="h-3 w-3" /> Add Row
              </button>
            </div>
            <div className="border border-slate-200 rounded-lg overflow-hidden">
              <table className="w-full min-w-[28rem] text-sm">
                <thead className="bg-slate-50 text-slate-500 text-xs">
                  <tr>
                    <th className="text-left px-3 py-2 font-medium">Description</th>
                    <th className="text-right px-3 py-2 font-medium w-20">Qty</th>
                    <th className="text-right px-3 py-2 font-medium w-28">Unit Price</th>
                    <th className="text-right px-3 py-2 font-medium w-28">Total</th>
                    <th className="w-10"></th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {fields.map((field, idx) => {
                    const amount = invoiceLineMinor(watch(`line_items.${idx}.quantity`), watch(`line_items.${idx}.unit_price`))
                    return (
                      <tr key={field.id}>
                        <td className="px-3 py-2">
                          <input
                            {...register(`line_items.${idx}.description`)}
                            className="input !py-1"
                            placeholder="Service description"
                          />
                        </td>
                        <td className="px-3 py-2">
                          <input
                            {...register(`line_items.${idx}.quantity`)}
                            className="input !py-1 text-right"
                          />
                        </td>
                        <td className="px-3 py-2">
                          <input
                            {...register(`line_items.${idx}.unit_price`)}
                            className="input !py-1 text-right"
                            placeholder="0.00"
                          />
                        </td>
                        <td className="px-3 py-2 text-right text-slate-700 font-medium">
                          {formatCurrency(decimalMoney(amount), watch('currency'))}
                        </td>
                        <td className="px-2 py-2">
                          <button
                            type="button"
                            onClick={() => remove(idx)}
                            disabled={fields.length === 1}
                            className="btn-ghost !p-1 text-slate-400 hover:text-red-500"
                          >
                            <Trash2 className="h-4 w-4" />
                          </button>
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
                <tfoot className="bg-slate-50">
                  <tr>
                    <td colSpan={3} className="px-3 py-2 text-right text-sm font-medium text-slate-700">
                      Total
                    </td>
                    <td className="px-3 py-2 text-right text-base font-bold text-slate-900">
                      {formatCurrency(decimalMoney(previewTotal), watch('currency'))}
                    </td>
                    <td></td>
                  </tr>
                </tfoot>
              </table>
            </div>
          </div>

          <div>
            <label className="label" htmlFor="invoices-notes">Notes</label>
            <textarea id="invoices-notes" {...register('notes')} className="input" rows={2} placeholder="Payment terms, thank you note…" />
          </div>

          {createMutation.error && (
            <p className="error-text">{(createMutation.error as Error).message}</p>
          )}

          <div className="flex gap-3 pt-2 sticky bottom-0 bg-white pb-1">
            <button type="button" onClick={onClose} className="btn-secondary flex-1">Cancel</button>
            <button type="submit" disabled={createMutation.isPending} className="btn-primary flex-1">
              {createMutation.isPending && <Loader2 className="h-4 w-4 animate-spin" />}
              Create Invoice
            </button>
          </div>
        </form>
    </WorkspaceDialog>
  )
}

// ─── Invoices Page ────────────────────────────────────────────
export default function InvoicesPage() {
  const [createOpen, setCreateOpen] = useState(false)
  const [paymentInvoice, setPaymentInvoice] = useState<Invoice | null>(null)
  const [statusFilter, setStatusFilter] = useState<InvoiceStatus | 'all'>('all')
  const qc = useQueryClient()
  const { user } = useAuth()
  const currency = user?.default_currency ?? 'INR'

  const { data: invoices = [], isLoading, isError, refetch } = useQuery({
    queryKey: ['invoices', { status: statusFilter }],
    queryFn: () =>
      invoicesApi.list(statusFilter !== 'all' ? { derived_status: statusFilter } : undefined),
  })

  const cancelMutation = useMutation({
    mutationFn: (id: string) => invoicesApi.cancel(id),
    onSuccess: () => { void refreshFinancialViews(qc) },
  })

  const statusOptions: Array<{ value: InvoiceStatus | 'all'; label: string }> = [
    { value: 'all', label: 'All' },
    { value: 'issued', label: 'Issued' },
    { value: 'partially_paid', label: 'Partial' },
    { value: 'paid', label: 'Paid' },
    { value: 'overdue', label: 'Overdue' },
    { value: 'cancelled', label: 'Cancelled' },
    { value: 'disputed', label: 'Disputed' },
    { value: 'written_off', label: 'Written off' },
  ]

  return (
    <div className="workspace-page">
      <WorkspaceHeader section="Accounts receivable" title="Invoices" description="Track what you billed, what is still owed, and when payments are due." icon={FileText} action={<button onClick={() => setCreateOpen(true)} className="btn-primary">           <Plus className="h-4 w-4" /> New Invoice         </button>} />

      {cancelMutation.error ? <p className="error-text" role="alert">{cancelMutation.error.message}</p> : null}
      {/* Status Filter */}
      <div className="workspace-toolbar" aria-label="Invoice status filter">
        {statusOptions.map(({ value, label }) => (
          <button
            key={value}
            onClick={() => setStatusFilter(value)} aria-pressed={statusFilter === value}
            className={
              statusFilter === value
                ? 'btn-primary !py-1.5 !text-xs'
                : 'btn-secondary !py-1.5 !text-xs'
            }
          >
            {label}
          </button>
        ))}
      </div>

      {isLoading ? (
        <WorkspaceState kind="loading" title="Loading invoices…" />
      ) : isError ? (
        <WorkspaceState kind="error" title="Could not load invoices." description="Check your connection and try again."
          action={<button type="button" className="btn-secondary" onClick={() => void refetch()}>Try again</button>} />
      ) : invoices.length === 0 ? (
        <WorkspaceState kind="empty" title="No invoices found." description="Add a record or try another filter." icon={FileText} />
      ) : (
        <WorkspaceRecords title="Invoices register" meta={invoices.length + (invoices.length === 1 ? " record" : " records")}>
          <table className="workspace-table" role="table" aria-label="Invoices register">
            <thead role="rowgroup" className="bg-slate-50 text-slate-500 text-xs">
              <tr role="row">
                <th role="columnheader" scope="col" className="text-left px-6 py-3 font-medium">Invoice #</th>
                <th role="columnheader" scope="col" className="text-left px-4 py-3 font-medium">Client / Project</th>
                <th role="columnheader" scope="col" className="text-left px-4 py-3 font-medium">Issue Date</th>
                <th role="columnheader" scope="col" className="text-left px-4 py-3 font-medium">Due Date</th>
                <th role="columnheader" scope="col" className="text-right px-4 py-3 font-medium">Total</th>
                <th role="columnheader" scope="col" className="text-right px-4 py-3 font-medium">Outstanding</th>
                <th role="columnheader" scope="col" className="text-center px-4 py-3 font-medium">Status</th>
                <th role="columnheader" scope="col" className="px-4 py-3"><span className="sr-only">Actions</span></th>
              </tr>
            </thead>
            <tbody role="rowgroup" className="divide-y divide-slate-50">
              {invoices.map((inv) => {
                const derived = inv.derived_status.toLowerCase() as InvoiceStatus
                const st = STATUS_MAP[derived]
                return (
                  <tr role="row" key={inv.id} className="hover:bg-slate-50">
                    <td role="cell" data-label="Invoice" className="px-6 py-4 font-medium text-slate-900">{inv.invoice_number}</td>
                    <td role="cell" data-label="Client / project" className="px-4 py-4">
                      <p className="text-slate-800">{inv.client_name ?? '—'}</p>
                      <p className="text-xs text-slate-400">{inv.project_name ?? ''}</p>
                    </td>
                    <td role="cell" data-label="Issued" className="px-4 py-4 text-slate-600">{formatDate(inv.issue_date)}</td>
                    <td role="cell" data-label="Due" className="px-4 py-4 text-slate-600">{formatDate(inv.due_date)}</td>
                    <td role="cell" data-label="Total" className="px-4 py-4 text-right font-semibold text-slate-900">
                      {formatCurrency(inv.total_amount, inv.currency ?? currency)}
                    </td>
                    <td role="cell" data-label="Outstanding" className="px-4 py-4 text-right text-slate-700">
                      {formatCurrency(inv.amount_due, inv.currency ?? currency)}
                    </td>
                    <td role="cell" data-label="Status" className="px-4 py-4 text-center">
                      <span className={st?.cls ?? 'badge-slate'}>{st?.label ?? inv.derived_status}</span>
                    </td>
                    <td role="cell" data-label="Action" className="px-4 py-4">
                      <div className="flex gap-1">
                        {inv.status === 'issued' && (minorUnits(inv.amount_due) ?? 0n) > 0n && (
                          <button
                            onClick={() => setPaymentInvoice(inv)}
                            className="btn-secondary !py-1 !text-xs"
                          >
                            Record Payment
                          </button>
                        )}
                        {inv.status !== 'cancelled' && (
                          <button
                            onClick={() => { if (window.confirm('Cancel this invoice?')) cancelMutation.mutate(inv.id) }}
                            className="btn-ghost !py-1 !text-xs text-red-500"
                          >
                            Cancel
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </WorkspaceRecords>
      )}

      {createOpen && <CreateInvoiceModal onClose={() => setCreateOpen(false)} />}
      {paymentInvoice && (
        <RecordPaymentModal
          invoice={paymentInvoice}
          onClose={() => setPaymentInvoice(null)}
        />
      )}
    </div>
  )
}

