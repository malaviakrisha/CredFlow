import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { Plus, FolderKanban, Loader2, ArrowLeft, TrendingUp, TrendingDown } from 'lucide-react'
import { Link } from 'react-router-dom'
import { projectsApi } from '@/api/projects'
import { clientsApi } from '@/api/clients'
import type { Project, ProjectCreate, ProjectStatus } from '@/types'
import { formatCurrency, formatDate } from '@/utils/format'
import { useAuth } from '@/hooks/useAuth'

const STATUS_LABELS: Record<ProjectStatus, string> = {
  active: 'Active',
  completed: 'Completed',
  on_hold: 'On Hold',
  cancelled: 'Cancelled',
}
const STATUS_COLORS: Record<ProjectStatus, string> = {
  active: 'badge-blue',
  completed: 'badge-green',
  on_hold: 'badge-yellow',
  cancelled: 'badge-slate',
}

const projectSchema = z.object({
  client_id: z.string().min(1, 'Client is required'),
  name: z.string().min(1, 'Project name is required'),
  description: z.string().optional(),
  contract_value: z.string().regex(/^\d+(\.\d{1,2})?$/, 'Enter a valid amount'),
  currency: z.string().default('INR'),
  status: z.enum(['active', 'completed', 'on_hold', 'cancelled']).default('active'),
  start_date: z.string().optional(),
  end_date: z.string().optional(),
})
type ProjectForm = z.infer<typeof projectSchema>

function ProjectModal({ project, onClose }: { project?: Project; onClose: () => void }) {
  const qc = useQueryClient()
  const { user } = useAuth()
  const isEdit = !!project

  const { data: clients = [] } = useQuery({
    queryKey: ['clients', { showArchived: false }],
    queryFn: () => clientsApi.list(false),
  })

  const { register, handleSubmit, formState: { errors } } = useForm<ProjectForm>({
    resolver: zodResolver(projectSchema),
    defaultValues: {
      client_id: project?.client_id ?? '',
      name: project?.name ?? '',
      description: project?.description ?? '',
      contract_value: project?.contract_value ?? '',
      currency: project?.currency ?? user?.default_currency ?? 'INR',
      status: (project?.status as ProjectStatus) ?? 'active',
      start_date: project?.start_date ?? '',
      end_date: project?.end_date ?? '',
    },
  })

  const createMutation = useMutation({
    mutationFn: (data: ProjectCreate) => projectsApi.create(data),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['projects'] }); onClose() },
  })
  const updateMutation = useMutation({
    mutationFn: (data: ProjectForm) => projectsApi.update(project!.id, data),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['projects'] }); onClose() },
  })

  const isPending = createMutation.isPending || updateMutation.isPending

  const onSubmit = (data: ProjectForm) => {
    if (isEdit) updateMutation.mutate(data)
    else createMutation.mutate(data as ProjectCreate)
  }

  return (
    <div className="fixed inset-0 bg-black/50 z-50 flex items-center justify-center p-4">
      <div className="bg-white rounded-2xl shadow-xl w-full max-w-lg">
        <div className="flex items-center justify-between px-6 py-4 border-b">
          <h3 className="font-semibold">{isEdit ? 'Edit Project' : 'New Project'}</h3>
          <button onClick={onClose} className="btn-ghost !p-1">✕</button>
        </div>
        <form onSubmit={handleSubmit(onSubmit)} className="p-6 space-y-4">
          <div>
            <label className="label">Client *</label>
            <select {...register('client_id')} className="input">
              <option value="">Select a client…</option>
              {clients.map((c) => (
                <option key={c.id} value={c.id}>{c.name}</option>
              ))}
            </select>
            {errors.client_id && <p className="error-text">{errors.client_id.message}</p>}
          </div>
          <div>
            <label className="label">Project Name *</label>
            <input {...register('name')} className="input" placeholder="Website Redesign" />
            {errors.name && <p className="error-text">{errors.name.message}</p>}
          </div>
          <div>
            <label className="label">Description</label>
            <textarea {...register('description')} className="input" rows={2} />
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="label">Contract Value *</label>
              <input {...register('contract_value')} className="input" placeholder="50000" />
              {errors.contract_value && <p className="error-text">{errors.contract_value.message}</p>}
            </div>
            <div>
              <label className="label">Currency</label>
              <select {...register('currency')} className="input">
                {['INR','USD','EUR','GBP'].map((c) => <option key={c}>{c}</option>)}
              </select>
            </div>
          </div>
          <div>
            <label className="label">Status</label>
            <select {...register('status')} className="input">
              {Object.entries(STATUS_LABELS).map(([v, l]) => (
                <option key={v} value={v}>{l}</option>
              ))}
            </select>
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="label">Start Date</label>
              <input {...register('start_date')} type="date" className="input" />
            </div>
            <div>
              <label className="label">End Date</label>
              <input {...register('end_date')} type="date" className="input" />
            </div>
          </div>
          <div className="flex gap-3 pt-2">
            <button type="button" onClick={onClose} className="btn-secondary flex-1">Cancel</button>
            <button type="submit" disabled={isPending} className="btn-primary flex-1">
              {isPending && <Loader2 className="h-4 w-4 animate-spin" />}
              {isEdit ? 'Save Changes' : 'Create Project'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}

export default function ProjectsPage() {
  const [modalOpen, setModalOpen] = useState(false)
  const [editProject, setEditProject] = useState<Project | undefined>()
  const { user } = useAuth()
  const currency = user?.default_currency ?? 'INR'

  const { data: projects = [], isLoading } = useQuery({
    queryKey: ['projects'],
    queryFn: () => projectsApi.list(),
  })

  return (
    <div className="p-8 space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Projects</h1>
          <p className="text-slate-500 text-sm mt-1">{projects.length} project{projects.length !== 1 ? 's' : ''}</p>
        </div>
        <button onClick={() => { setEditProject(undefined); setModalOpen(true) }} className="btn-primary">
          <Plus className="h-4 w-4" /> New Project
        </button>
      </div>

      {isLoading ? (
        <div className="flex justify-center py-16"><Loader2 className="h-8 w-8 animate-spin text-brand-600" /></div>
      ) : projects.length === 0 ? (
        <div className="card py-16 flex flex-col items-center text-slate-400 gap-3">
          <FolderKanban className="h-12 w-12 opacity-30" />
          <p className="text-sm">No projects yet. Create your first project!</p>
        </div>
      ) : (
        <div className="card divide-y divide-slate-50">
          {projects.map((p) => (
            <div key={p.id} className="flex items-center gap-4 px-6 py-4">
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2">
                  <Link to={`/projects/${p.id}`} className="font-medium text-slate-900 text-sm hover:text-brand-600">
                    {p.name}
                  </Link>
                  <span className={STATUS_COLORS[p.status as ProjectStatus]}>{STATUS_LABELS[p.status as ProjectStatus]}</span>
                </div>
                <p className="text-xs text-slate-500">{p.client_name ?? '—'}</p>
              </div>
              <div className="text-right shrink-0">
                <p className="text-sm font-semibold text-slate-900">
                  {formatCurrency(p.contract_value, p.currency ?? currency)}
                </p>
                <p className="text-xs text-slate-400">Contract Value</p>
              </div>
              <div className="text-xs text-slate-400 shrink-0">
                {formatDate(p.start_date)}
              </div>
              <button onClick={() => { setEditProject(p); setModalOpen(true) }} className="btn-ghost !p-2">
                ✎
              </button>
            </div>
          ))}
        </div>
      )}

      {modalOpen && <ProjectModal project={editProject} onClose={() => setModalOpen(false)} />}
    </div>
  )
}

// ── Project Detail Page ───────────────────────────────────────
export function ProjectDetailPage() {
  const { user } = useAuth()
  // Extract id from URL manually (no useParams to keep file self-contained)
  const id = window.location.pathname.split('/').pop() ?? ''
  const currency = user?.default_currency ?? 'INR'

  const { data: project, isLoading } = useQuery({
    queryKey: ['projects', id, 'profitability'],
    queryFn: () => projectsApi.getProfitability(id),
    enabled: !!id,
  })

  if (isLoading) return <div className="flex justify-center py-16"><Loader2 className="h-8 w-8 animate-spin text-brand-600" /></div>
  if (!project) return <div className="p-8 text-slate-500">Project not found.</div>

  const margin = parseFloat(project.profit_margin_percent ?? '0')
  const isPositive = margin >= 0

  const metrics = [
    { label: 'Contract Value', value: project.contract_value, color: 'text-slate-900' },
    { label: 'Total Invoiced', value: project.total_invoiced, color: 'text-brand-700' },
    { label: 'Total Received', value: project.total_received, color: 'text-green-700' },
    { label: 'Costs Incurred', value: project.total_costs_incurred, color: 'text-orange-600' },
    { label: 'Costs Paid', value: project.total_costs_paid, color: 'text-orange-700' },
    { label: 'Net Cash Flow', value: project.net_cash_flow, color: parseFloat(project.net_cash_flow) >= 0 ? 'text-green-700' : 'text-red-600' },
  ]

  return (
    <div className="p-8 space-y-6">
      <div className="flex items-center gap-3">
        <Link to="/projects" className="btn-ghost !p-2">
          <ArrowLeft className="h-4 w-4" />
        </Link>
        <div>
          <h1 className="text-2xl font-bold text-slate-900">{project.name}</h1>
          <p className="text-slate-500 text-sm">{project.client_name ?? '—'}</p>
        </div>
        <span className={`ml-auto ${STATUS_COLORS[project.status as ProjectStatus]}`}>
          {STATUS_LABELS[project.status as ProjectStatus]}
        </span>
      </div>

      {/* Margin Banner */}
      <div className={`card p-6 flex items-center gap-4 ${isPositive ? 'border-green-200' : 'border-red-200'}`}>
        {isPositive ? <TrendingUp className="h-8 w-8 text-green-600" /> : <TrendingDown className="h-8 w-8 text-red-600" />}
        <div>
          <p className="text-sm text-slate-500">Profit Margin</p>
          <p className={`text-3xl font-bold ${isPositive ? 'text-green-600' : 'text-red-600'}`}>
            {margin.toFixed(2)}%
          </p>
        </div>
      </div>

      {/* Metrics Grid */}
      <div className="grid grid-cols-2 md:grid-cols-3 gap-4">
        {metrics.map(({ label, value, color }) => (
          <div key={label} className="card p-5">
            <p className="text-xs text-slate-500 mb-1">{label}</p>
            <p className={`text-xl font-bold ${color}`}>
              {formatCurrency(value, project.currency ?? currency)}
            </p>
          </div>
        ))}
      </div>
    </div>
  )
}

