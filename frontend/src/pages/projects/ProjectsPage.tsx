import { WorkspaceHeader, WorkspaceRecords, WorkspaceState, WorkspaceDialog } from '@/components/workspace/Workspace'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { Plus, FolderKanban, Loader2, ArrowLeft, Pencil, TrendingUp, TrendingDown } from 'lucide-react'
import { Link, useParams } from 'react-router-dom'
import { projectsApi } from '@/api/projects'
import { clientsApi } from '@/api/clients'
import type { Project, ProjectCreate, ProjectStatus, ProjectUpdate } from '@/types'
import { formatCurrency, formatDate } from '@/utils/format'
import { useAuth } from '@/hooks/useAuth'
import { getApiErrorMessage } from '@/api/client'

const STATUS_LABELS: Record<ProjectStatus, string> = {
  draft: 'Draft',
  active: 'Active',
  completed: 'Completed',
  on_hold: 'On Hold',
  cancelled: 'Cancelled',
}
const STATUS_COLORS: Record<ProjectStatus, string> = {
  draft: 'badge-slate',
  active: 'badge-blue',
  completed: 'badge-positive',
  on_hold: 'badge-yellow',
  cancelled: 'badge-slate',
}

const moneyAmount = z.string().trim().regex(/^\d{1,12}(\.\d{1,2})?$/, 'Use a non-negative amount with at most two decimals')

const projectSchema = z.object({
  client_id: z.string().min(1, 'Client is required'),
  name: z.string().trim().min(1, 'Project name is required').max(200),
  description: z.string().optional(),
  contract_value: moneyAmount,
  estimated_remaining_costs: moneyAmount.or(z.literal('')),
  status: z.enum(['draft', 'active', 'completed', 'on_hold', 'cancelled']).default('active'),
  start_date: z.string().optional(),
  end_date: z.string().optional(),
}).refine((data) => !data.start_date || !data.end_date || data.end_date >= data.start_date, {
  message: 'End date must be on or after the start date',
  path: ['end_date'],
})
type ProjectForm = z.infer<typeof projectSchema>

function ProjectModal({ project, onClose }: { project?: Project; onClose: () => void }) {
  const qc = useQueryClient()
  const { user } = useAuth()
  const isEdit = !!project

  const { data: clients = [], isLoading: loadingClients, error: clientsError, refetch: retryClients } = useQuery({
    queryKey: ['clients', { showArchived: false }],
    queryFn: () => clientsApi.list(false),
    enabled: !isEdit,
  })

  const { register, handleSubmit, formState: { errors } } = useForm<ProjectForm>({
    resolver: zodResolver(projectSchema),
    defaultValues: {
      client_id: project?.client_id ?? '',
      name: project?.name ?? '',
      description: project?.description ?? '',
      contract_value: project?.contract_value ?? '',
      estimated_remaining_costs: project?.estimated_remaining_costs ?? '',
      status: (project?.status as ProjectStatus) ?? 'active',
      start_date: project?.start_date ?? '',
      end_date: project?.end_date ?? '',
    },
  })

  const onSaved = () => {
    for (const key of ['projects', 'clients', 'analytics', 'dashboard', 'insights']) {
      void qc.invalidateQueries({ queryKey: [key] })
    }
    onClose()
  }
  const createMutation = useMutation({
    mutationFn: (data: ProjectCreate) => projectsApi.create(data),
    onSuccess: onSaved,
  })
  const updateMutation = useMutation({
    mutationFn: (data: ProjectUpdate) => projectsApi.update(project!.id, data),
    onSuccess: onSaved,
  })

  const isPending = createMutation.isPending || updateMutation.isPending

  const error = createMutation.error ?? updateMutation.error
  const onSubmit = (data: ProjectForm) => {
    const { client_id, ...values } = data
    const details = {
      ...values,
      description: values.description?.trim() || null,
      estimated_remaining_costs: values.estimated_remaining_costs || '0.00',
      start_date: values.start_date || null,
      end_date: values.end_date || null,
    }
    if (isEdit) updateMutation.mutate(details)
    else createMutation.mutate({ client_id, ...details, currency: user?.default_currency })
  }

  return (
    <WorkspaceDialog title={isEdit ? 'Edit Project' : 'New Project'} onClose={onClose} size="medium" busy={isPending}>
        <form onSubmit={handleSubmit(onSubmit)} className="p-6 space-y-4">
          <div>
            <label className="label">Client *</label>
            {project ? (
              <>
                <input type="hidden" {...register('client_id')} />
                <p className="text-sm text-slate-700">{project.client_name ?? 'Existing client'}</p>
                <p className="text-xs text-slate-500">The client cannot be changed on an existing project.</p>
              </>
            ) : (
              <>
                <select {...register('client_id')} className="input" disabled={loadingClients || !!clientsError}>
                  <option value="">{loadingClients ? 'Loading clients…' : 'Select a client…'}</option>
                  {clients.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
                </select>
                {errors.client_id && <p className="error-text">{errors.client_id.message}</p>}
                {clientsError && <div role="alert" className="error-text">
                  {getApiErrorMessage(clientsError, 'Could not load clients.')}{' '}
                  <button type="button" className="underline" onClick={() => void retryClients()}>Try again</button>
                </div>}
                {!loadingClients && !clientsError && clients.length === 0 && <p className="text-sm text-slate-500">
                  <Link to="/clients" className="text-brand-700 underline">Create a client first</Link> to add a project.
                </p>}
              </>
            )}
          </div>
          <div>
            <label className="label" htmlFor="projects-name">Project Name *</label>
            <input id="projects-name" {...register('name')} className="input" placeholder="Website Redesign" />
            {errors.name && <p className="error-text">{errors.name.message}</p>}
          </div>
          <div>
            <label className="label" htmlFor="projects-description">Description</label>
            <textarea id="projects-description" {...register('description')} className="input" rows={2} />
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="label" htmlFor="projects-contract_value">Contract Value *</label>
              <input id="projects-contract_value" {...register('contract_value')} inputMode="decimal" className="input" placeholder="50000" />
              {errors.contract_value && <p className="error-text">{errors.contract_value.message}</p>}
            </div>
            <div>
              <label className="label">Currency</label>
              <p className="input bg-slate-50 text-slate-600">{project?.currency ?? user?.default_currency ?? 'INR'}</p>
              <p className="text-xs text-slate-500 mt-1">{project ? 'Currency is fixed after creation.' : 'Your workspace currency.'}</p>
            </div>
          </div>
          <div>
            <label className="label" htmlFor="projects-estimated_remaining_costs">Estimated remaining costs</label>
            <input id="projects-estimated_remaining_costs" {...register('estimated_remaining_costs')} inputMode="decimal" className="input" placeholder="0.00" />
            <p className="text-xs text-slate-500 mt-1">Future costs for the profit estimate; not money already spent.</p>
            {errors.estimated_remaining_costs && <p className="error-text">{errors.estimated_remaining_costs.message}</p>}
          </div>
          <div>
            <label className="label" htmlFor="projects-status">Status</label>
            <select id="projects-status" {...register('status')} className="input">
              {Object.entries(STATUS_LABELS).map(([v, l]) => (
                <option key={v} value={v}>{l}</option>
              ))}
            </select>
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="label" htmlFor="projects-start_date">Start Date</label>
              <input id="projects-start_date" {...register('start_date')} type="date" className="input" />
            </div>
            <div>
              <label className="label" htmlFor="projects-end_date">End Date</label>
              <input id="projects-end_date" {...register('end_date')} type="date" className="input" />
              {errors.end_date && <p className="error-text">{errors.end_date.message}</p>}
            </div>
          </div>
          {error && <p className="error-text" role="alert">{getApiErrorMessage(error, 'Could not save this project.')}</p>}
          <div className="flex gap-3 pt-2">
            <button type="button" onClick={onClose} className="btn-secondary flex-1">Cancel</button>
            <button type="submit" disabled={isPending || (!isEdit && (loadingClients || !!clientsError || !clients.length))} className="btn-primary flex-1">
              {isPending && <Loader2 className="h-4 w-4 animate-spin" />}
              {isEdit ? 'Save Changes' : 'Create Project'}
            </button>
          </div>
        </form>
    </WorkspaceDialog>
  )
}

export default function ProjectsPage() {
  const [modalOpen, setModalOpen] = useState(false)
  const [editProject, setEditProject] = useState<Project | undefined>()
  const { user } = useAuth()
  const currency = user?.default_currency ?? 'INR'

  const { data: projects = [], isLoading, isError, error, refetch } = useQuery({
    queryKey: ['projects'],
    queryFn: () => projectsApi.list(),
  })

  return (
    <div className="workspace-page">
      <WorkspaceHeader section="Work portfolio" title="Projects" description="See each contract, its client, and how the work is progressing." icon={FolderKanban} action={<button onClick={() => { setEditProject(undefined); setModalOpen(true) }} className="btn-primary">           <Plus className="h-4 w-4" /> New Project         </button>} />

      {isLoading ? (
        <WorkspaceState kind="loading" title="Loading projects…" />
      ) : isError ? (
        <WorkspaceState kind="error" title="Could not load projects." description={getApiErrorMessage(error, 'Could not load projects.')}
          action={<button type="button" className="btn-secondary" onClick={() => void refetch()}>Try again</button>} />
      ) : projects.length === 0 ? (
        <WorkspaceState kind="empty" title="No projects found." description="Add a record or try another filter." icon={FolderKanban} />
      ) : (
        <WorkspaceRecords title="Projects register" meta={projects.length + (projects.length === 1 ? " record" : " records")}>
          {projects.map((p) => (
            <div key={p.id} className="workspace-list-row">
              <div className="flex-1 min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <Link to={`/projects/${p.id}`} className="font-medium text-slate-900 text-sm hover:text-brand-600">
                    {p.name}
                  </Link>
                  <span className={STATUS_COLORS[p.status as ProjectStatus]}>{STATUS_LABELS[p.status as ProjectStatus]}</span>
                </div>
                <p className="text-xs text-slate-500">{p.client_name ?? '—'}</p>
              </div>
              <div className="workspace-number">
                <p className="text-sm font-semibold text-slate-900">
                  {formatCurrency(p.contract_value, p.currency ?? currency)}
                </p>
                <p className="text-xs workspace-muted">Contract value · Starts {formatDate(p.start_date)}</p>
              </div>
              <button onClick={() => { setEditProject(p); setModalOpen(true) }} aria-label={`Edit project ${p.name}`} className="workspace-icon-action">
                <Pencil size={17} aria-hidden="true" />
              </button>
            </div>
          ))}
        </WorkspaceRecords>
      )}

      {modalOpen && <ProjectModal project={editProject} onClose={() => setModalOpen(false)} />}
    </div>
  )
}

// ── Project Detail Page ───────────────────────────────────────
export function ProjectDetailPage() {
  const { user } = useAuth()
  const { id = '' } = useParams()
  const currency = user?.default_currency ?? 'INR'

  const { data: project, isLoading, isError, error, refetch } = useQuery({
    queryKey: ['projects', id, 'profitability'],
    queryFn: () => projectsApi.getProfitability(id),
    enabled: !!id,
  })

  if (isLoading) return <div className="workspace-page"><WorkspaceState kind="loading" title="Loading project…" /></div>
  if (isError) return <div className="workspace-page"><WorkspaceState kind="error" title="Could not load this project."
      description={getApiErrorMessage(error, 'Check your connection and try again.')}
      action={<button type="button" className="btn-secondary" onClick={() => void refetch()}>Try again</button>} /></div>
  if (!project) return <div className="workspace-page"><WorkspaceState kind="empty" title="Project not found." icon={FolderKanban}
    action={<Link to="/projects" className="btn-secondary">Back to projects</Link>} /></div>

  const margin = project.estimated_profit_margin_percent
  const isPositive = margin === null || Number(margin) >= 0

  const metrics = [
    { label: 'Contract Value', value: project.contract_value, color: 'text-slate-900' },
    { label: 'Total Invoiced', value: project.total_invoiced, color: 'text-brand-700' },
    { label: 'Total Received', value: project.total_received, color: 'text-blue-800' },
    { label: 'Costs Incurred', value: project.costs_incurred, color: 'text-orange-600' },
    { label: 'Costs Paid', value: project.costs_paid, color: 'text-orange-700' },
    { label: 'Outstanding Invoices', value: project.outstanding_invoices, color: 'text-slate-900' },
    ...(project.disputed_balance && Number(project.disputed_balance) > 0
      ? [{ label: 'Disputed Balance', value: project.disputed_balance, color: 'text-amber-700' }] : []),
    { label: 'Estimated Remaining Costs', value: project.estimated_remaining_costs, color: 'text-slate-900' },
    { label: 'Estimated Profit', value: project.estimated_total_profit, color: 'text-slate-900' },
    { label: 'Net Cash Flow', value: project.net_cash_flow, color: parseFloat(project.net_cash_flow) >= 0 ? 'text-blue-800' : 'text-red-600' },
  ]

  return (
    <div className="workspace-page">
      <Link to="/projects" className="btn-secondary w-fit"><ArrowLeft size={16} aria-hidden="true" /> Back to projects</Link>
      <WorkspaceHeader section="Project ledger" title={project.name} icon={FolderKanban}
        description={(project.client_name ?? 'Client not listed') + ' · ' + project.currency}
        meta={STATUS_LABELS[project.status as ProjectStatus]} />
      {/* Margin Banner */}
      <div className={`card p-6 flex items-center gap-4 ${isPositive ? 'border-blue-200' : 'border-red-200'}`}>
        {isPositive ? <TrendingUp className="h-8 w-8 text-blue-700" /> : <TrendingDown className="h-8 w-8 text-red-600" />}
        <div>
          <p className="text-sm text-slate-500">Estimated Profit Margin</p>
          <p className={`text-3xl font-bold ${isPositive ? 'text-blue-700' : 'text-red-600'}`}>
            {margin === null ? 'Not available' : margin + '%'}
          </p>
        </div>
      </div>

      {/* Metrics Grid */}
      <div className="grid grid-cols-1 min-[420px]:grid-cols-2 xl:grid-cols-3 gap-3">
        {metrics.map(({ label, value, color }) => (
          <div key={label} className="card min-w-0 rounded-2xl p-4">
            <p className="text-xs text-slate-500 mb-1">{label}</p>
            <p className={`workspace-number text-xl font-bold break-words ${color}`}>
              {formatCurrency(value, project.currency ?? currency)}
            </p>
          </div>
        ))}
      </div>
    </div>
  )
}

