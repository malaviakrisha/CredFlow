import { useEffect, useState, useRef } from 'react'
import { Link } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import {
  UploadCloud,
  FileSearch,
  CheckCircle2,
  XCircle,
  Clock,
  Loader2,
  FileText,
  AlertTriangle,
  ExternalLink,
  Eye,
  X,
} from 'lucide-react'
import { documentsApi } from '@/api/documents'
import { projectsApi } from '@/api/projects'
import { invoicesApi } from '@/api/invoices'
import { expensesApi } from '@/api/expenses'
import type { DocumentConfirm, DocumentTargetType, ExpenseCategory } from '@/types'
import { formatDate, formatFileSize } from '@/utils/format'
import axios from 'axios'

const STATUS_CONFIG: Record<
  string,
  { label: string; cls: string; icon: React.ElementType }
> = {
  needs_review: { label: 'Needs Review', cls: 'badge-yellow', icon: Clock },
  confirmed: { label: 'Confirmed', cls: 'badge-green', icon: CheckCircle2 },
  rejected: { label: 'Rejected', cls: 'badge-red', icon: XCircle },
  processing: { label: 'Processing', cls: 'badge-blue', icon: Loader2 },
  pending: { label: 'Pending', cls: 'badge-slate', icon: Clock },
  uploaded: { label: 'Uploaded', cls: 'badge-slate', icon: Clock },
  queued: { label: 'Queued', cls: 'badge-slate', icon: Clock },
  failed: { label: 'OCR needs help', cls: 'badge-red', icon: AlertTriangle },
}

function errorText(error: unknown, fallback: string): string {
  if (axios.isAxiosError(error)) {
    const data = error.response?.data
    if (typeof data?.detail === 'string') return data.detail
    if (typeof data?.error?.details?.[0]?.msg === 'string') return data.error.details[0].msg
    if (typeof data?.error?.message === 'string') return data.error.message
  }
  return fallback
}

function ReviewStudioModal({ docId, onClose }: { docId: string; onClose: () => void }) {
  const qc = useQueryClient()
  const { data: doc, isLoading, error: docError, refetch } = useQuery({
    queryKey: ['document', docId],
    queryFn: () => documentsApi.get(docId),
  })
  const { data: projects = [] } = useQuery({
    queryKey: ['projects'],
    queryFn: () => projectsApi.list(),
  })
  const [targetType, setTargetType] = useState<DocumentTargetType>('expense')
  const [invoiceMode, setInvoiceMode] = useState<'total' | 'items'>('total')
  const [totalAmount, setTotalAmount] = useState('')
  const [currency, setCurrency] = useState('')
  const [issueDate, setIssueDate] = useState('')
  const [dueDate, setDueDate] = useState('')
  const [invoiceNumber, setInvoiceNumber] = useState('')
  const [vendorName, setVendorName] = useState('')
  const [projectId, setProjectId] = useState('')
  const [category, setCategory] = useState<ExpenseCategory>('other')
  const [notes, setNotes] = useState('')
  const [items, setItems] = useState<NonNullable<DocumentConfirm['items']>>([
    { description: '', quantity: '1', unit_price: '', tax_rate: '' },
  ])
  const [allocations, setAllocations] = useState<NonNullable<DocumentConfirm['allocations']>>([])
  const [previewSrc, setPreviewSrc] = useState<string>()
  const [previewError, setPreviewError] = useState(false)
  const [previewAttempt, setPreviewAttempt] = useState(0)
  const [reviewed, setReviewed] = useState(false)
  const extraction = doc?.latest_extraction

  useEffect(() => {
    const ext = extraction?.extracted_data
    if (!ext) return
    setTotalAmount((value) => value || String(ext.total_amount ?? ''))
    setInvoiceNumber((value) => value || String(ext.invoice_number ?? ''))
    setVendorName((value) => value || String(ext.vendor_name ?? ''))
    if (extraction.parser_version === 'credflow-ocr-v1.1') {
      setCurrency((value) => value || String(ext.currency ?? ''))
      setIssueDate((value) => value || String(ext.issue_date ?? ''))
      setDueDate((value) => value || String(ext.due_date ?? ''))
    }
  }, [extraction])

  useEffect(() => {
    const link = doc?.preview_url
    setPreviewError(false)
    setPreviewSrc(undefined)
    if (!link) return
    if (!link.startsWith('/')) {
      if (link.startsWith('https://')) setPreviewSrc(link)
      else setPreviewError(true)
      return
    }
    let active = true
    let objectUrl: string | undefined
    documentsApi.loadPrivatePreview(docId).then((blob) => {
      if (active) {
        objectUrl = URL.createObjectURL(blob)
        setPreviewSrc(objectUrl)
      }
    }).catch(() => { if (active) setPreviewError(true) })
    return () => {
      active = false
      if (objectUrl) URL.revokeObjectURL(objectUrl)
    }
  }, [doc?.preview_url, docId, previewAttempt])

  const confirmMutation = useMutation({
    mutationFn: (payload: DocumentConfirm) => documentsApi.confirm(docId, payload),
    onSuccess: () => {
      for (const key of ['document', 'documents', 'invoices', 'expenses', 'analytics', 'projects', 'clients']) {
        void qc.invalidateQueries({ queryKey: [key] })
      }
    },
  })
  const retryMutation = useMutation({
    mutationFn: () => documentsApi.retry(docId),
    onSuccess: (updatedDoc) => {
      qc.setQueryData(['document', docId], updatedDoc)
      void qc.invalidateQueries({ queryKey: ['documents'] })
      setReviewed(false)
    },
  })
  const rejectMutation = useMutation({
    mutationFn: () => documentsApi.reject(docId),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['documents'] })
      onClose()
    },
  })

  const linkedType = confirmMutation.data?.confirmed_target_type ?? extraction?.confirmed_target_type
  const linkedId = confirmMutation.data?.confirmed_target_id ?? extraction?.confirmed_target_id
  const isConfirmed = doc?.status === 'confirmed' || confirmMutation.isSuccess
  const linked = useQuery({
    queryKey: ['document-target', linkedType, linkedId],
    queryFn: async () => linkedType === 'invoice'
      ? { type: 'invoice' as const, data: await invoicesApi.get(linkedId!) }
      : { type: 'expense' as const, data: await expensesApi.get(linkedId!) },
    enabled: Boolean(isConfirmed && linkedId && (linkedType === 'invoice' || linkedType === 'expense')),
  })

  const handleConfirm = (event: React.FormEvent) => {
    event.preventDefault()
    if (!reviewed) return
    const common = {
      total_amount: totalAmount,
      currency: currency.trim().toUpperCase(),
      issue_date: issueDate,
      notes: notes.trim() || undefined,
    }
    confirmMutation.mutate(targetType === 'invoice'
      ? { ...common, target_type: 'invoice', project_id: projectId, invoice_number: invoiceNumber.trim(),
          due_date: dueDate, items: invoiceMode === 'items' ? items : [] }
      : { ...common, target_type: 'expense', vendor_name: vendorName.trim(), category, allocations })
  }

  if (!doc) {
    return (
      <div className="fixed inset-0 bg-black/60 z-50 grid place-items-center p-4">
        <div className="bg-white rounded-2xl p-8 space-y-4">
          <p>{isLoading ? 'Loading Review Studio…' : errorText(docError, 'Could not load this document.')}</p>
          {!isLoading && <button onClick={() => void refetch()} className="btn-secondary">Try again</button>}
          <button onClick={onClose} className="btn-secondary">Close</button>
        </div>
      </div>
    )
  }

  const canReview = doc.status === 'needs_review' || doc.status === 'failed'
  const busy = confirmMutation.isPending || retryMutation.isPending || rejectMutation.isPending
  const confidence = extraction?.confidence_score == null
    ? 'Unknown'
    : Number.isFinite(Number(extraction.confidence_score))
      ? new Intl.NumberFormat(undefined, { style: 'percent' }).format(Number(extraction.confidence_score))
      : 'Unknown'
  const saveError = confirmMutation.error ?? retryMutation.error ?? rejectMutation.error
  const signedPreview = Boolean(doc.preview_url?.startsWith('https://'))
  const chooseProject = (value: string, onChange: (value: string) => void) => (
    <select value={value} onChange={(event) => onChange(event.target.value)} className="input" required>
      <option value="">Choose a project</option>
      {projects.filter((project) => !currency || project.currency === currency.trim().toUpperCase()).map((project) =>
        <option key={project.id} value={project.id}>{project.name}</option>
      )}
    </select>
  )
  const amountInput = (value: string, onChange: (value: string) => void, label: string, required = true) => (
    <label className="label">{label}
      <input className="input" inputMode="decimal" value={value} onChange={(event) => onChange(event.target.value)}
        pattern="[0-9]+([.][0-9]{1,2})?" placeholder="0.00" required={required} />
    </label>
  )

  return (
    <div className="fixed inset-0 bg-black/60 z-50 grid place-items-center p-2 sm:p-4">
      <section className="bg-white rounded-2xl shadow-2xl w-full max-w-6xl h-[92vh] flex flex-col overflow-hidden"
        role="dialog" aria-modal="true" aria-label="OCR Review Studio">
        <header className="p-4 sm:p-6 border-b flex justify-between items-start">
          <div>
            <h2 className="font-bold text-slate-900">OCR Review Studio</h2>
            <p className="text-xs text-slate-600 break-all">{doc.original_filename} · {formatFileSize(doc.file_size_bytes)}</p>
            <span className={STATUS_CONFIG[doc.status]?.cls ?? 'badge-slate'}>
              {STATUS_CONFIG[doc.status]?.label ?? doc.status}
            </span>
          </div>
          <button onClick={onClose} className="btn-ghost" aria-label="Close review"><X className="h-5 w-5" /></button>
        </header>

        <div className="flex-1 grid md:grid-cols-2 overflow-y-auto md:overflow-hidden">
          <section className="bg-slate-50 p-4 border-b md:border-r space-y-3 md:overflow-y-auto">
            <h3 className="font-semibold">Original document</h3>
            {previewSrc ? (
              <>
                <a href={previewSrc} target="_blank" rel="noopener noreferrer"
                  className="text-sm text-brand-700 inline-flex gap-1 items-center">
                  Open in new tab <ExternalLink className="h-3 w-3" />
                </a>
                {doc.mime_type === 'application/pdf'
                  ? <iframe src={previewSrc + '#toolbar=0'} className="w-full min-h-56 md:h-[55vh] rounded border"
                      title="PDF preview" referrerPolicy="no-referrer" />
                  : <img src={previewSrc} onError={() => setPreviewError(true)} alt="Document preview"
                      className="max-h-[55vh] max-w-full rounded border" />}
              </>
            ) : <p className="text-sm text-slate-600" role="status">
              {doc.preview_url && !previewError ? 'Loading preview…' : 'Preview unavailable. You can still review manually.'}
            </p>}
            {(previewError || signedPreview) && <button type="button" className="btn-secondary"
              onClick={() => { void refetch(); setPreviewAttempt((attempt) => attempt + 1) }}>Refresh preview</button>}
            {extraction && <div className="space-y-2 rounded border p-3 text-xs">
              <p className="font-medium">Extraction confidence (heuristic): {confidence}</p>
              {extraction.warnings.map((warning, index) =>
                <p className="text-amber-800" key={index}>{warning}</p>
              )}
            </div>}
          </section>

          {isConfirmed ? (
            <section className="p-4 sm:p-6 space-y-3" role="status">
              <h3 className="font-semibold">Document confirmed</h3>
              {linked.isLoading && <p>Loading the linked record…</p>}
              {linked.isError && <p>Could not load the linked record. <button className="btn-secondary"
                onClick={() => void linked.refetch()}>Retry</button></p>}
              {!linkedId && <p>This older document has no linked record available.</p>}
              {linked.data && <>
                <p>{linked.data.type === 'invoice' ? 'Invoice ' + linked.data.data.invoice_number : linked.data.data.vendor_name}</p>
                <p>{linked.data.data.currency} {linked.data.data.total_amount}</p>
                <Link className="text-brand-700 underline" to={linked.data.type === 'invoice' ? '/invoices' : '/expenses'} onClick={onClose}>
                  Open {linked.data.type === 'invoice' ? 'invoices' : 'expenses'}
                </Link>
              </>}
            </section>
          ) : canReview ? (
            <form onSubmit={handleConfirm} className="p-4 sm:p-6 space-y-4 md:overflow-y-auto">
              {doc.status === 'failed' && <div className="rounded border border-amber-200 bg-amber-50 p-3">
                <p className="text-sm">OCR could not read this file. Retry or fill in the details yourself.</p>
                <button type="button" disabled={busy} className="btn-secondary mt-2" onClick={() => retryMutation.mutate()}>
                  {retryMutation.isPending ? 'Retrying…' : 'Retry OCR'}
                </button>
              </div>}
              <fieldset className="space-y-4" disabled={busy}>
                <label className="label">Record type
                  <select value={targetType} className="input" onChange={(event) => {
                    setTargetType(event.target.value as DocumentTargetType)
                    setReviewed(false)
                  }}>
                    <option value="expense">Vendor expense (cost incurred, not a payment)</option>
                    <option value="invoice">Invoice issued to a client (not cash received)</option>
                  </select>
                </label>
                <div className="grid sm:grid-cols-2 gap-3">
                  {amountInput(totalAmount, setTotalAmount, 'Reviewed total')}
                  <label className="label">Currency code
                    <input className="input uppercase" value={currency} maxLength={3} pattern="[A-Za-z]{3}"
                      placeholder="e.g. INR" required onChange={(event) => {
                        setCurrency(event.target.value)
                        setProjectId('')
                        setAllocations([])
                      }} />
                  </label>
                  <label className="label">{targetType === 'invoice' ? 'Issue date' : 'Incurred date'}
                    <input type="date" value={issueDate} required className="input"
                      onChange={(event) => setIssueDate(event.target.value)} />
                  </label>
                  {targetType === 'invoice' && <label className="label">Due date
                    <input type="date" value={dueDate} min={issueDate || undefined} required className="input"
                      onChange={(event) => setDueDate(event.target.value)} />
                  </label>}
                </div>

                {targetType === 'invoice' ? <>
                  <label className="label">Project{chooseProject(projectId, setProjectId)}</label>
                  <label className="label">Invoice number
                    <input className="input" value={invoiceNumber} required maxLength={100}
                      onChange={(event) => setInvoiceNumber(event.target.value)} />
                  </label>
                  <label className="label">Invoice review mode
                    <select className="input" value={invoiceMode}
                      onChange={(event) => setInvoiceMode(event.target.value as 'total' | 'items')}>
                      <option value="total">Use reviewed total (no separate tax breakout)</option>
                      <option value="items">Review and itemize lines and taxes</option>
                    </select>
                  </label>
                  {invoiceMode === 'items' && <>
                    <p className="text-sm text-slate-600">The server checks that the lines including tax equal the reviewed total.</p>
                    {items.map((item, index) => {
                      const setItem = (key: keyof typeof item, value: string) =>
                        setItems(items.map((row, at) => at === index ? { ...row, [key]: value } : row))
                      return <fieldset key={index} className="grid sm:grid-cols-2 gap-2 rounded border p-3">
                        <legend>Line {index + 1}</legend>
                        <label className="label">Description
                          <input className="input" value={item.description} required
                            onChange={(event) => setItem('description', event.target.value)} />
                        </label>
                        {amountInput(item.quantity, (value) => setItem('quantity', value), 'Quantity')}
                        {amountInput(item.unit_price, (value) => setItem('unit_price', value), 'Unit price')}
                        {amountInput(item.tax_rate, (value) => setItem('tax_rate', value), 'Tax % (enter 0 if none)')}
                        {items.length > 1 && <button type="button" className="btn-secondary"
                          onClick={() => setItems(items.filter((_, at) => at !== index))}>Remove line</button>}
                      </fieldset>
                    })}
                    <button type="button" className="btn-secondary" onClick={() =>
                      setItems([...items, { description: '', quantity: '1', unit_price: '', tax_rate: '' }])}>Add line</button>
                  </>}
                </> : <>
                  <label className="label">Vendor
                    <input className="input" value={vendorName} required maxLength={150}
                      onChange={(event) => setVendorName(event.target.value)} />
                  </label>
                  <label className="label">Category
                    <select className="input" value={category}
                      onChange={(event) => setCategory(event.target.value as ExpenseCategory)}>
                      <option value="other">Other</option>
                      <option value="software_license">Software license</option>
                      <option value="hosting_cloud">Cloud / hosting</option>
                      <option value="subcontractor">Subcontractor</option>
                      <option value="equipment">Equipment</option>
                      <option value="office_supplies">Office supplies</option>
                      <option value="marketing">Marketing</option>
                      <option value="travel">Travel</option>
                      <option value="professional_services">Professional services</option>
                    </select>
                  </label>
                  <p className="text-sm text-slate-600">Project splits are optional. No payment will be recorded here.</p>
                  {allocations.map((split, index) => {
                    const change = (key: keyof typeof split, value: string) =>
                      setAllocations(allocations.map((row, at) => at === index ? { ...row, [key]: value } : row))
                    return <div key={index} className="grid sm:grid-cols-2 gap-2 rounded border p-3">
                      <label className="label">Project {index + 1}
                        {chooseProject(split.project_id, (value) => change('project_id', value))}
                      </label>
                      {amountInput(split.allocated_amount, (value) => change('allocated_amount', value), 'Allocated amount')}
                      <button type="button" className="btn-secondary" onClick={() =>
                        setAllocations(allocations.filter((_, at) => at !== index))}>Remove split</button>
                    </div>
                  })}
                  <button type="button" className="btn-secondary" onClick={() =>
                    setAllocations([...allocations, { project_id: '', allocated_amount: '' }])}>Add project split</button>
                </>}

                <label className="label">Notes
                  <textarea rows={2} value={notes} className="input" onChange={(event) => setNotes(event.target.value)} />
                </label>
                <label className="flex gap-2 text-sm items-start">
                  <input type="checkbox" required checked={reviewed} onChange={(event) => setReviewed(event.target.checked)} />
                  I verified the dates, amount and currency against the document.
                </label>
              </fieldset>
              {saveError && <p role="alert" className="rounded bg-red-50 p-3 text-sm text-red-700">{errorText(saveError, 'Could not save this document.')}</p>}
              <div className="flex flex-wrap justify-between gap-3">
                <button type="button" disabled={busy} onClick={() => rejectMutation.mutate()} className="btn-secondary">Reject document</button>
                <button type="submit" disabled={busy || !reviewed} className="btn-primary">
                  {confirmMutation.isPending ? 'Confirming…' : 'Confirm and create record'}
                </button>
              </div>
            </form>
          ) : <p className="p-4">This document is {STATUS_CONFIG[doc.status]?.label?.toLowerCase() ?? doc.status}.</p>}
        </div>
      </section>
    </div>
  )
}

// ─── Documents Page Main ────────────────────────────────────────────────
export default function DocumentsPage() {
  const [selectedDocId, setSelectedDocId] = useState<string | null>(null)
  const [uploadProgress, setUploadProgress] = useState<number | null>(null)
  const [uploadError, setUploadError] = useState<string | null>(null)
  const [isDragging, setIsDragging] = useState(false)
  const fileInputRef = useRef<HTMLInputElement>(null)
  const qc = useQueryClient()

  const { data: documents = [], isLoading, error: documentsError, refetch } = useQuery({
    queryKey: ['documents'],
    queryFn: () => documentsApi.list(),
  })

  const uploadMutation = useMutation({
    mutationFn: (file: File) =>
      documentsApi.upload(file, (progress) => setUploadProgress(progress)),
    onSuccess: (newDoc) => {
      setUploadProgress(null)
      setUploadError(null)
      qc.invalidateQueries({ queryKey: ['documents'] })
      setSelectedDocId(newDoc.id)
    },
    onError: (error) => {
      setUploadProgress(null)
      setUploadError(errorText(error, 'Upload failed. Please try again.'))
    },
  })

  const handleFiles = (files: FileList | null) => {
    if (!files || files.length === 0) return
    const file = files[0]
    setUploadError(null)
    uploadMutation.mutate(file)
  }

  return (
    <div className="p-8 space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">OCR Review Studio</h1>
          <p className="text-slate-500 text-sm mt-1">
            Automated PDF & receipt text parsing with deterministic human-in-the-loop verification
          </p>
        </div>
      </div>

      {/* Drag & Drop Upload Zone */}
      <div
        onDragOver={(e) => {
          e.preventDefault()
          setIsDragging(true)
        }}
        onDragLeave={() => setIsDragging(false)}
        onDrop={(e) => {
          e.preventDefault()
          setIsDragging(false)
          handleFiles(e.dataTransfer.files)
        }}
        onClick={() => fileInputRef.current?.click()}
        className={`card p-8 border-2 border-dashed flex flex-col items-center justify-center cursor-pointer transition-all ${
          isDragging
            ? 'border-brand-500 bg-brand-50/50'
            : 'border-slate-300 hover:border-brand-400 bg-white'
        }`}
      >
        <input
          ref={fileInputRef}
          type="file"
          accept="application/pdf,image/jpeg,image/png"
          className="hidden"
          onChange={(e) => handleFiles(e.target.files)}
        />
        <div className="p-3 bg-brand-50 text-brand-600 rounded-full mb-3">
          <UploadCloud className="h-8 w-8" />
        </div>
        <p className="font-semibold text-slate-900 text-base">
          Drag and drop your financial document here
        </p>
        <p className="text-slate-500 text-xs mt-1">
          Supports PDF, JPEG, PNG up to 10MB • Magic-byte verified & SHA-256 deduplicated
        </p>

        {uploadProgress !== null && (
          <div className="w-full max-w-xs mt-4">
            <div className="flex justify-between text-xs font-semibold text-slate-600 mb-1">
              <span>Uploading & Processing OCR…</span>
              <span>{uploadProgress}%</span>
            </div>
            <div className="w-full bg-slate-200 h-2 rounded-full overflow-hidden">
              <div
                className="bg-brand-600 h-full transition-all duration-200"
                style={{ width: `${uploadProgress}%` }}
              />
            </div>
          </div>
        )}

        {uploadError && (
          <p className="error-text mt-3 font-medium">{uploadError}</p>
        )}
      </div>

      {/* Document Queue Table */}
      {documentsError ? (
        <div className="card p-6">
          <p role="alert">{errorText(documentsError, 'Could not load documents.')}</p>
          <button className="btn-secondary mt-2" onClick={() => void refetch()}>Retry</button>
        </div>
      ) : isLoading ? (
        <div className="flex justify-center py-16">
          <Loader2 className="h-8 w-8 animate-spin text-brand-600" />
        </div>
      ) : documents.length === 0 ? (
        <div className="card py-16 flex flex-col items-center text-slate-400 gap-3">
          <FileSearch className="h-12 w-12 opacity-30" />
          <p className="text-sm">No documents uploaded yet. Drop a PDF or receipt above!</p>
        </div>
      ) : (
        <div className="card overflow-hidden">
          <div className="px-6 py-4 border-b border-slate-100 flex items-center justify-between">
            <h2 className="font-semibold text-slate-900 text-sm">Processing Queue</h2>
            <span className="text-xs text-slate-500">{documents.length} document{documents.length !== 1 ? 's' : ''}</span>
          </div>

          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-slate-500 text-xs">
              <tr>
                <th className="text-left px-6 py-3 font-medium">Filename</th>
                <th className="text-left px-4 py-3 font-medium">Uploaded</th>
                <th className="text-left px-4 py-3 font-medium">Size</th>
                <th className="text-left px-4 py-3 font-medium">Type</th>
                <th className="text-center px-4 py-3 font-medium">Status</th>
                <th className="px-4 py-3"></th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-50">
              {documents.map((d) => {
                const conf = STATUS_CONFIG[d.status] ?? STATUS_CONFIG.pending
                const Icon = conf.icon
                return (
                  <tr key={d.id} className="hover:bg-slate-50 transition-colors">
                    <td className="px-6 py-4">
                      <div className="flex items-center gap-3">
                        <FileText className="h-5 w-5 text-slate-400 shrink-0" />
                        <span className="font-medium text-slate-900">{d.original_filename}</span>
                      </div>
                    </td>
                    <td className="px-4 py-4 text-slate-600">{formatDate(d.created_at)}</td>
                    <td className="px-4 py-4 text-slate-600">{formatFileSize(d.file_size_bytes)}</td>
                    <td className="px-4 py-4 text-slate-500 text-xs uppercase font-mono">
                      {d.mime_type.split('/')[1] || d.mime_type}
                    </td>
                    <td className="px-4 py-4 text-center">
                      <span className={`inline-flex items-center gap-1.5 ${conf.cls}`}>
                        <Icon className="h-3 w-3" />
                        {conf.label}
                      </span>
                    </td>
                    <td className="px-4 py-4 text-right">
                      <button
                        onClick={() => setSelectedDocId(d.id)}
                        className="btn-primary !py-1 !px-3 !text-xs"
                      >
                        <Eye className="h-3.5 w-3.5 mr-1" />
                        {d.status === 'confirmed' ? 'View Record' : 'Review & Confirm'}
                      </button>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}

      {/* Review Modal */}
      {selectedDocId && (
        <ReviewStudioModal
          docId={selectedDocId}
          onClose={() => setSelectedDocId(null)}
        />
      )}
    </div>
  )
}

