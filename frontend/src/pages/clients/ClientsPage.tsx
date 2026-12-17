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
    <div className="fixed inset-0 bg-black/50 z-50 flex items-center justify-center p-4">
      <div className="bg-white rounded-2xl shadow-xl w-full max-w-md">
        <div className="flex items-center justify-between px-6 py-4 border-b">
          <h3 className="font-semibold text-slate-900">{isEdit ? 'Edit Client' : 'New Client'}</h3>
          <button onClick={onClose} className="btn-ghost !p-1">✕</button>
        </div>
        <form onSubmit={handleSubmit(onSubmit)} className="p-6 space-y-4">
          <div>
            <label className="label">Client Name *</label>
            <input {...register('name')} className="input" placeholder="Acme Corp" />
            {errors.name && <p className="error-text">{errors.name.message}</p>}
          </div>
          <div>
            <label className="label">Contact Email</label>
            <input {...register('email')} type="email" className="input" placeholder="contact@acme.com" />
            {errors.email && <p className="error-text">{errors.email.message}</p>}
          </div>
          <div>
            <label className="label">Contact Phone</label>
            <input {...register('phone')} className="input" placeholder="+91 98765 43210" />
          </div>
          <div>
            <label className="label">Billing Address</label>
            <textarea {...register('billing_address')} className="input" rows={3} placeholder="123 Main St, Mumbai 400001" />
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
      </div>
    </div>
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
    <div className="p-8 space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Clients</h1>
          <p className="text-slate-500 text-sm mt-1">{isError ? 'Client list unavailable' : clients.length + (clients.length === 1 ? ' client' : ' clients')}</p>
        </div>
        <button onClick={openCreate} className="btn-primary">
          <Plus className="h-4 w-4" /> New Client
        </button>
      </div>

      {/* Filters */}
      <div className="flex gap-3">
        <div className="relative flex-1 max-w-sm">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search clients…"
            className="input pl-9"
          />
        </div>
        <button
          onClick={() => setShowArchived((v) => !v)}
          className={showArchived ? 'btn-primary' : 'btn-secondary'}
        >
          <Archive className="h-4 w-4" />
          {showArchived ? 'Showing Archived' : 'Show Archived'}
        </button>
      </div>

      {archiveMutation.error && <p role="alert" className="error-text">{getApiErrorMessage(archiveMutation.error, 'Could not update the client.')}</p>}
      {/* List */}
      {isLoading ? (
        <div className="flex justify-center py-16">
          <Loader2 className="h-8 w-8 animate-spin text-brand-600" />
        </div>
      ) : isError ? (
        <div className="card p-6" role="alert">
          <p>{getApiErrorMessage(error, 'Could not load clients.')}</p>
          <button type="button" className="btn-secondary mt-3" onClick={() => void refetch()}>Try again</button>
        </div>
      ) : filtered.length === 0 ? (
        <div className="card py-16 flex flex-col items-center text-slate-400 gap-3">
          <Users className="h-12 w-12 opacity-30" />
          <p className="text-sm">No clients found. Add your first client!</p>
          <button onClick={openCreate} className="btn-primary mt-2">
            <Plus className="h-4 w-4" /> Add Client
          </button>
        </div>
      ) : (
        <div className="card divide-y divide-slate-50">
          {filtered.map((c) => (
            <div key={c.id} className="flex items-center gap-4 px-6 py-4">
              <div className="w-10 h-10 rounded-full bg-brand-100 text-brand-700 flex items-center justify-center font-semibold text-sm shrink-0">
                {c.name[0]?.toUpperCase()}
              </div>
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2">
                  <p className="font-medium text-slate-900 text-sm">{c.name}</p>
                  {c.is_archived && (
                    <span className="badge-slate text-xs">Archived</span>
                  )}
                </div>
                <p className="text-xs text-slate-500">{[c.email, c.phone].filter(Boolean).join(' · ') || '—'}</p>
              </div>
              <div className="text-xs text-slate-400 shrink-0">
                <p>Added {formatDate(c.created_at)}</p>
                {c.currency && <p className="text-slate-700">Outstanding: {formatCurrency(c.outstanding_balance, c.currency)}</p>}
                {c.currency && c.disputed_balance && Number(c.disputed_balance) > 0 &&
                  <p className="text-amber-700">Disputed: {formatCurrency(c.disputed_balance, c.currency)}</p>}
              </div>
              <div className="flex items-center gap-1 shrink-0">
                <button onClick={() => openEdit(c)} aria-label={`Edit client ${c.name}`} className="btn-ghost !p-2">
                  <Edit2 className="h-4 w-4" />
                </button>
                <button
                  onClick={() => archiveMutation.mutate({ id: c.id, archive: !c.is_archived })}
                  className="btn-ghost !p-2"
                  title={c.is_archived ? 'Unarchive' : 'Archive'}
                >
                  {c.is_archived ? (
                    <ArchiveRestore className="h-4 w-4 text-green-600" />
                  ) : (
                    <Archive className="h-4 w-4 text-slate-500" />
                  )}
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Modal */}
      {modalOpen && (
        <ClientModal client={editClient} onClose={() => setModalOpen(false)} />
      )}
    </div>
  )
}

