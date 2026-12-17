import { WorkspaceHeader, WorkspaceRecords, WorkspaceState, WorkspaceDialog } from '@/components/workspace/Workspace'
import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { Plus, Search, Archive, ArchiveRestore, Edit2, Loader2, Users } from 'lucide-react'
import { clientsApi } from '@/api/clients'
import type { Client, ClientCreate } from '@/types'
import { formatCurrency, formatDate } from '@/utils/format'
import { getApiErrorMessage } from '@/api/client'

// ─── Schema ──────────────────────────────────────────────────
const clientSchema = z.object({
  name: z.string().trim().min(1, 'Client name is required').max(150),
  email: z.string().trim().email('Invalid email').or(z.literal('')).optional(),
  phone: z.string().trim().max(50).optional(),
  billing_address: z.string().optional(),
})
type ClientForm = z.infer<typeof clientSchema>

// ─── Modal ───────────────────────────────────────────────────
function ClientModal({
  client,
  onClose,
}: {
  client?: Client
  onClose: () => void
}) {
  const qc = useQueryClient()
  const isEdit = !!client

  const { register, handleSubmit, formState: { errors } } = useForm<ClientForm>({
    resolver: zodResolver(clientSchema),
    defaultValues: {
      name: client?.name ?? '',
      email: client?.email ?? '',
      phone: client?.phone ?? '',
      billing_address: client?.billing_address ?? '',
    },
  })

  const createMutation = useMutation({
    mutationFn: (data: ClientCreate) => clientsApi.create(data),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['clients'] }); onClose() },
  })
  const updateMutation = useMutation({
    mutationFn: (data: ClientCreate) => clientsApi.update(client!.id, data),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['clients'] }); onClose() },
  })

  const isPending = createMutation.isPending || updateMutation.isPending
  const error = createMutation.error ?? updateMutation.error

  const onSubmit = (data: ClientForm) => {
    const payload: ClientCreate = {
      name: data.name,
      email: data.email || null,
      phone: data.phone || null,
      billing_address: data.billing_address?.trim() || null,
    }
    if (isEdit) updateMutation.mutate(payload)
    else createMutation.mutate(payload)
  }

  return (
    <WorkspaceDialog title={isEdit ? 'Edit Client' : 'New Client'} onClose={onClose} size="small" busy={isPending}>
        <form onSubmit={handleSubmit(onSubmit)} className="p-6 space-y-4">
          <div>
            <label className="label" htmlFor="clients-name">Client Name *</label>
            <input id="clients-name" {...register('name')} className="input" placeholder="Acme Corp" />
            {errors.name && <p className="error-text">{errors.name.message}</p>}
          </div>
          <div>
            <label className="label" htmlFor="clients-email">Contact Email</label>
            <input id="clients-email" {...register('email')} type="email" className="input" placeholder="contact@acme.com" />
            {errors.email && <p className="error-text">{errors.email.message}</p>}
          </div>
          <div>
            <label className="label" htmlFor="clients-phone">Contact Phone</label>
            <input id="clients-phone" {...register('phone')} className="input" placeholder="+91 98765 43210" />
          </div>
          <div>
            <label className="label" htmlFor="clients-billing_address">Billing Address</label>
            <textarea id="clients-billing_address" {...register('billing_address')} className="input" rows={3} placeholder="123 Main St, Mumbai 400001" />
          </div>
          {error && <p className="error-text" role="alert">{getApiErrorMessage(error, 'Could not save the client.')}</p>}
          <div className="flex gap-3 pt-2">
            <button type="button" onClick={onClose} className="btn-secondary flex-1">Cancel</button>
            <button type="submit" disabled={isPending} className="btn-primary flex-1">
              {isPending && <Loader2 className="h-4 w-4 animate-spin" />}
              {isEdit ? 'Save Changes' : 'Create Client'}
            </button>
          </div>
        </form>
    </WorkspaceDialog>
  )
}

// ─── Page ────────────────────────────────────────────────────
export default function ClientsPage() {
  const [showArchived, setShowArchived] = useState(false)
  const [search, setSearch] = useState('')
  const [modalOpen, setModalOpen] = useState(false)
  const [editClient, setEditClient] = useState<Client | undefined>()
  const qc = useQueryClient()

  const { data: clients = [], isLoading, isError, error, refetch } = useQuery({
    queryKey: ['clients', { showArchived }],
    queryFn: () => clientsApi.list(showArchived),
  })

  const archiveMutation = useMutation({
    mutationFn: ({ id, archive }: { id: string; archive: boolean }) =>
      archive ? clientsApi.archive(id) : clientsApi.unarchive(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['clients'] }),
  })

  const filtered = clients.filter((c) =>
    c.name.toLowerCase().includes(search.toLowerCase()) ||
    c.email?.toLowerCase().includes(search.toLowerCase()),
  )

  const openCreate = () => { setEditClient(undefined); setModalOpen(true) }
  const openEdit = (c: Client) => { setEditClient(c); setModalOpen(true) }

  return (
    <div className="workspace-page">
      {/* Header */}
      <WorkspaceHeader section="Relationships" title="Clients" description="Manage billing contacts and see what each client still owes." icon={Users} action={<button onClick={openCreate} className="btn-primary">           <Plus className="h-4 w-4" /> New Client         </button>} />

      {/* Filters */}
      <div className="workspace-toolbar" aria-label="Client filters">
        <div className="relative flex-[1_1_12rem] min-w-0 max-w-sm">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search clients…" aria-label="Search clients" type="search"
            className="input pl-9"
          />
        </div>
        <button
          onClick={() => setShowArchived((v) => !v)} aria-pressed={showArchived}
          className={showArchived ? 'btn-primary' : 'btn-secondary'}
        >
          <Archive className="h-4 w-4" />
          {showArchived ? 'Showing Archived' : 'Show Archived'}
        </button>
      </div>

      {archiveMutation.error && <p role="alert" className="error-text">{getApiErrorMessage(archiveMutation.error, 'Could not update the client.')}</p>}
      {/* List */}
      {isLoading ? (
        <WorkspaceState kind="loading" title="Loading clients…" />
      ) : isError ? (
        <WorkspaceState kind="error" title="Could not load clients." description={getApiErrorMessage(error, 'Could not load clients.')}
          action={<button type="button" className="btn-secondary" onClick={() => void refetch()}>Try again</button>} />
      ) : filtered.length === 0 ? (
        <WorkspaceState kind="empty" title="No clients found." description={search ? "Try another name or email." : "Add your first client to organize billing and balances."} icon={Users} />
      ) : (
        <WorkspaceRecords title="Clients register" meta={filtered.length + (filtered.length === 1 ? " record" : " records")}>
          {filtered.map((c) => (
            <div key={c.id} className="workspace-list-row">
              <div className="workspace-list-identity">
              <div className="w-11 h-11 rounded-xl bg-[#e5f1dc] text-[#195d40] flex items-center justify-center font-semibold text-sm shrink-0">
                {c.name[0]?.toUpperCase()}
              </div>
              <div className="flex-1 min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <p className="font-medium text-slate-900 text-sm">{c.name}</p>
                  {c.is_archived && (
                    <span className="badge-slate text-xs">Archived</span>
                  )}
                </div>
                <p className="text-xs text-slate-500">{[c.email, c.phone].filter(Boolean).join(' · ') || '—'}</p>
              </div>
              </div>
              <div className="space-y-1 text-xs workspace-muted">
                <p>Added {formatDate(c.created_at)}</p>
                {c.currency && <p className="font-semibold workspace-balance">Outstanding: {formatCurrency(c.outstanding_balance, c.currency)}</p>}
                {c.currency && c.disputed_balance && Number(c.disputed_balance) > 0 &&
                  <p className="text-amber-700">Disputed: {formatCurrency(c.disputed_balance, c.currency)}</p>}
              </div>
              <div className="workspace-row-actions">
                <button onClick={() => openEdit(c)} aria-label={`Edit client ${c.name}`} className="workspace-icon-action">
                  <Edit2 className="h-4 w-4" />
                </button>
                <button
                  onClick={() => archiveMutation.mutate({ id: c.id, archive: !c.is_archived })}
                  className="workspace-icon-action"
                  aria-label={(c.is_archived ? "Unarchive " : "Archive ") + c.name}
                  title={c.is_archived ? 'Unarchive' : 'Archive'}
                >
                  {c.is_archived ? (
                    <ArchiveRestore className="h-4 w-4 text-blue-700" />
                  ) : (
                    <Archive className="h-4 w-4 text-slate-500" />
                  )}
                </button>
              </div>
            </div>
          ))}
        </WorkspaceRecords>
      )}

      {/* Modal */}
      {modalOpen && (
        <ClientModal client={editClient} onClose={() => setModalOpen(false)} />
      )}
    </div>
  )
}

