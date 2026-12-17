import { useState, useRef } from 'react'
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
  Trash2,
  Eye,
  X,
} from 'lucide-react'
import { documentsApi } from '@/api/documents'
import { projectsApi } from '@/api/projects'
import type { DocumentConfirm, DocumentTargetType, ExpenseCategory } from '@/types'
import { formatDate, formatFileSize } from '@/utils/format'
import { useAuth } from '@/hooks/useAuth'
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
}

// ─── Split Screen HITL Review Studio Modal ──────────────────────────────
function ReviewStudioModal({
  docId,
  onClose,
}: {
  docId: string
  onClose: () => void
}) {
  const qc = useQueryClient()
  const { user } = useAuth()

  const { data: doc, isLoading: isDocLoading } = useQuery({
    queryKey: ['document', docId],
    queryFn: () => documentsApi.get(docId),
  })

  const { data: projects = [] } = useQuery({
    queryKey: ['projects'],
    queryFn: () => projectsApi.list(),
  })

  const ext = doc?.latest_extraction?.extracted_data
  const [targetType, setTargetType] = useState<DocumentTargetType>('invoice')
  const [totalAmount, setTotalAmount] = useState('')
  const [currency, setCurrency] = useState(user?.default_currency ?? 'INR')
  const [issueDate, setIssueDate] = useState(new Date().toISOString().split('T')[0])
  const [dueDate, setDueDate] = useState('')
  const [invoiceNumber, setInvoiceNumber] = useState('')
  const [vendorName, setVendorName] = useState('')
  const [projectId, setProjectId] = useState('')
  const [category, setCategory] = useState<ExpenseCategory>('software_license')
  const [notes, setNotes] = useState('')
  const [initialized, setInitialized] = useState(false)

  // Pre-fill fields once doc loads
  if (doc && !initialized) {
    if (ext) {
      if (ext.total_amount) setTotalAmount(String(ext.total_amount))
      if (ext.currency) setCurrency(String(ext.currency))
      const parsedDate = ext.issue_date || ext.date
      if (parsedDate) {
        setIssueDate(String(parsedDate))
        setDueDate(String(parsedDate))
      }
      if (ext.due_date) setDueDate(String(ext.due_date))
      if (ext.invoice_number) setInvoiceNumber(String(ext.invoice_number))
      if (ext.vendor_name) setVendorName(String(ext.vendor_name))
    }
    setInitialized(true)
  }

  const confirmMutation = useMutation({
    mutationFn: (payload: DocumentConfirm) => documentsApi.confirm(docId, payload),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['documents'] })
      qc.invalidateQueries({ queryKey: ['invoices'] })
      qc.invalidateQueries({ queryKey: ['expenses'] })
      qc.invalidateQueries({ queryKey: ['analytics'] })
      onClose()
    },
  })

  const rejectMutation = useMutation({
    mutationFn: () => documentsApi.reject(docId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['documents'] })
      onClose()
    },
  })

  const handleConfirm = (e: React.FormEvent) => {
    e.preventDefault()
    const payload: DocumentConfirm = {
      target_type: targetType,
      total_amount: totalAmount,
      currency,
      issue_date: issueDate,
      notes: notes || undefined,
    }
    if (targetType === 'invoice') {
      payload.project_id = projectId || undefined
      payload.invoice_number = invoiceNumber || undefined
      payload.due_date = dueDate || issueDate
    } else {
      payload.vendor_name = vendorName || undefined
      payload.category = category
    }
    confirmMutation.mutate(payload)
  }

  if (isDocLoading || !doc) {
    return (
      <div className="fixed inset-0 bg-black/60 z-50 flex items-center justify-center p-4">
        <div className="bg-white rounded-2xl p-8 flex items-center gap-3">
          <Loader2 className="h-6 w-6 animate-spin text-brand-600" />
          <p className="text-sm font-medium text-slate-700">Loading Review Studio…</p>
        </div>
      </div>
    )
  }

  const isConfirmed = doc.status === 'confirmed'
  const isPdf = doc.mime_type === 'application/pdf'

  return (
    <div className="fixed inset-0 bg-black/60 z-50 flex items-center justify-center p-4">
      <div className="bg-white rounded-2xl shadow-2xl w-full max-w-6xl h-[92vh] flex flex-col overflow-hidden">
        {/* Header */}
        <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between shrink-0 bg-slate-50">
          <div>
            <div className="flex items-center gap-2">
              <h2 className="font-bold text-slate-900 text-lg">OCR Review Studio</h2>
              <span className={STATUS_CONFIG[doc.status]?.cls ?? 'badge-slate'}>
                {STATUS_CONFIG[doc.status]?.label ?? doc.status}
              </span>
            </div>
            <p className="text-xs text-slate-500 mt-0.5">
              {doc.original_filename} • {formatFileSize(doc.file_size_bytes)}
            </p>
          </div>
          <button onClick={onClose} className="btn-ghost !p-1.5 text-slate-400 hover:text-slate-600">
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Split Screen Content */}
        <div className="flex-1 flex overflow-hidden">
          {/* Left: Document Preview */}
          <div className="w-1/2 border-r border-slate-200 bg-slate-100 flex flex-col overflow-hidden">
            <div className="p-3 bg-white border-b border-slate-200 flex items-center justify-between text-xs text-slate-500">
              <span className="font-medium">Original Document</span>
              {doc.preview_url && (
                <a
                  href={doc.preview_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1 text-brand-600 hover:text-brand-700"
                >
                  Open in New Tab <ExternalLink className="h-3 w-3" />
                </a>
              )}
            </div>

            <div className="flex-1 overflow-auto p-4 flex items-center justify-center">
              {doc.preview_url ? (
                isPdf ? (
                  <iframe
                    src={`${doc.preview_url}#toolbar=0`}
                    className="w-full h-full rounded border border-slate-300 bg-white shadow-sm"
                    title="PDF Preview"
                  />
                ) : (
                  <img
                    src={doc.preview_url}
                    alt="Document preview"
                    className="max-w-full max-h-full object-contain rounded border border-slate-300 shadow-sm"
                  />
                )
              ) : (
                <div className="text-center text-slate-400 p-8">
                  <FileText className="h-16 w-16 mx-auto mb-2 opacity-30" />
                  <p className="text-sm">Preview unavailable (presigned URL expired)</p>
                </div>
              )}
            </div>

            {/* Extractor Warnings & Heuristics */}
            {doc.latest_extraction && (
              <div className="p-4 bg-slate-50 border-t border-slate-200 max-h-32 overflow-y-auto text-xs">
                <div className="flex items-center justify-between mb-1">
                  <span className="font-semibold text-slate-700">Extractor Engine:</span>
                  <span className="text-slate-500 font-mono">
                    v{doc.latest_extraction.parser_version} • Confidence: {doc.latest_extraction.confidence_score ?? '95%'}
                  </span>
                </div>
                {doc.latest_extraction.warnings?.length > 0 ? (
                  <div className="space-y-1 mt-1">
                    {doc.latest_extraction.warnings.map((w, i) => (
                      <div key={i} className="flex items-center gap-1.5 text-amber-600">
                        <AlertTriangle className="h-3 w-3 shrink-0" />
                        <span>{w}</span>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-green-700 flex items-center gap-1 mt-1">
                    <CheckCircle2 className="h-3.5 w-3.5" /> High-confidence deterministic extraction
                  </p>
                )}
              </div>
            )}
          </div>

          {/* Right: Human-in-the-Loop Confirmation Form */}
          <div className="w-1/2 flex flex-col bg-white overflow-hidden">
            <form onSubmit={handleConfirm} className="flex-1 flex flex-col justify-between p-6 overflow-y-auto">
              <div className="space-y-5">
                <div>
                  <label className="label">Target Financial Record Type</label>
                  <p className="text-xs text-slate-500 mb-2">
                    Are you billing a client (Money In), or recording a cost you incurred (Money Out)?
                  </p>
                  <div className="grid grid-cols-2 gap-3">
                    <button
                      type="button"
                      onClick={() => setTargetType('invoice')}
                      className={`p-3 rounded-xl border text-left transition-all ${
                        targetType === 'invoice'
                          ? 'border-brand-600 bg-brand-50/80 ring-2 ring-brand-500/20'
                          : 'border-slate-200 hover:bg-slate-50'
                      }`}
                    >
                      <p className={`text-sm font-bold ${targetType === 'invoice' ? 'text-brand-700' : 'text-slate-900'}`}>
                        Client Invoice (Money In)
                      </p>
                      <p className="text-xs text-slate-500 mt-0.5">
                        You billed your client (Receivable)
                      </p>
                    </button>
                    <button
                      type="button"
                      onClick={() => setTargetType('expense')}
                      className={`p-3 rounded-xl border text-left transition-all ${
                        targetType === 'expense'
                          ? 'border-brand-600 bg-brand-50/80 ring-2 ring-brand-500/20'
                          : 'border-slate-200 hover:bg-slate-50'
                      }`}
                    >
                      <p className={`text-sm font-bold ${targetType === 'expense' ? 'text-brand-700' : 'text-slate-900'}`}>
                        Vendor Expense (Money Out)
                      </p>
                      <p className="text-xs text-slate-500 mt-0.5">
                        Supplier / tool you paid (Payable)
                      </p>
                    </button>
                  </div>
                </div>

                {/* Common fields */}
                <div className="grid grid-cols-2 gap-4">
                  <div>
                    <label className="label">Total Amount *</label>
                    <input
                      type="text"
                      value={totalAmount}
                      onChange={(e) => setTotalAmount(e.target.value)}
                      className="input font-semibold"
                      placeholder="0.00"
                      required
                    />
                  </div>
                  <div>
                    <label className="label">Currency</label>
                    <select
                      value={currency}
                      onChange={(e) => setCurrency(e.target.value)}
                      className="input"
                    >
                      {['INR', 'USD', 'EUR', 'GBP'].map((c) => (
                        <option key={c} value={c}>{c}</option>
                      ))}
                    </select>
                  </div>
                </div>

                {/* Invoice target fields */}
                {targetType === 'invoice' && (
                  <div className="space-y-4 p-4 rounded-xl bg-slate-50 border border-slate-200">
                    <div>
                      <label className="label">Project Association *</label>
                      <select
                        value={projectId}
                        onChange={(e) => setProjectId(e.target.value)}
                        className="input"
                        required
                      >
                        <option value="">Select client project…</option>
                        {projects.map((p) => (
                          <option key={p.id} value={p.id}>
                            {p.name} ({p.client_name ?? 'Client'})
                          </option>
                        ))}
                      </select>
                    </div>

                    <div className="grid grid-cols-2 gap-4">
                      <div>
                        <label className="label">Invoice Number *</label>
                        <input
                          type="text"
                          value={invoiceNumber}
                          onChange={(e) => setInvoiceNumber(e.target.value)}
                          className="input"
                          required
                        />
                      </div>
                      <div>
                        <label className="label">Issue Date *</label>
                        <input
                          type="date"
                          value={issueDate}
                          onChange={(e) => setIssueDate(e.target.value)}
                          className="input"
                          required
                        />
                      </div>
                    </div>

                    <div>
                      <label className="label">Due Date</label>
                      <input
                        type="date"
                        value={dueDate}
                        onChange={(e) => setDueDate(e.target.value)}
                        className="input"
                      />
                    </div>
                  </div>
                )}

                {/* Expense target fields */}
                {targetType === 'expense' && (
                  <div className="space-y-4 p-4 rounded-xl bg-slate-50 border border-slate-200">
                    <div className="grid grid-cols-2 gap-4">
                      <div>
                        <label className="label">Vendor Name *</label>
                        <input
                          type="text"
                          value={vendorName}
                          onChange={(e) => setVendorName(e.target.value)}
                          className="input"
                          placeholder="AWS, Google, GitHub"
                          required
                        />
                      </div>
                      <div>
                        <label className="label">Category</label>
                        <select
                          value={category}
                          onChange={(e) => setCategory(e.target.value as ExpenseCategory)}
                          className="input"
                        >
                          <option value="software_license">Software License</option>
                          <option value="hosting_cloud">Cloud / Hosting</option>
                          <option value="subcontractor">Subcontractor</option>
                          <option value="equipment">Equipment</option>
                          <option value="office_supplies">Office Supplies</option>
                          <option value="marketing">Marketing</option>
                          <option value="other">Other</option>
                        </select>
                      </div>
                    </div>

                    <div>
                      <label className="label">Incurred Date *</label>
                      <input
                        type="date"
                        value={issueDate}
                        onChange={(e) => setIssueDate(e.target.value)}
                        className="input"
                        required
                      />
                    </div>
                  </div>
                )}

                <div>
                  <label className="label">Notes / Description</label>
                  <textarea
                    value={notes}
                    onChange={(e) => setNotes(e.target.value)}
                    className="input"
                    rows={2}
                    placeholder="Optional details or reviewer notes…"
                  />
                </div>

                {confirmMutation.error && (
                  <div className="bg-red-50 border border-red-200 rounded-lg p-3">
                    <p className="text-sm text-red-700">
                      {axios.isAxiosError(confirmMutation.error)
                        ? confirmMutation.error.response?.data?.detail ??
                          confirmMutation.error.response?.data?.error?.message ??
                          confirmMutation.error.message
                        : (confirmMutation.error as Error).message}
                    </p>
                  </div>
                )}
              </div>

              {/* Action Buttons */}
              <div className="pt-6 border-t border-slate-100 flex items-center justify-between gap-3 shrink-0">
                <button
                  type="button"
                  onClick={() => rejectMutation.mutate()}
                  disabled={rejectMutation.isPending || isConfirmed}
                  className="btn-danger !bg-red-50 !text-red-700 hover:!bg-red-100 border border-red-200"
                >
                  {rejectMutation.isPending ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <Trash2 className="h-4 w-4" />
                  )}
                  Reject Document
                </button>

                <div className="flex gap-2">
                  <button type="button" onClick={onClose} className="btn-secondary">
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={confirmMutation.isPending || isConfirmed}
                    className="btn-primary"
                  >
                    {confirmMutation.isPending ? (
                      <Loader2 className="h-4 w-4 animate-spin" />
                    ) : (
                      <CheckCircle2 className="h-4 w-4" />
                    )}
                    {isConfirmed ? 'Already Confirmed' : 'Confirm & Create Record'}
                  </button>
                </div>
              </div>
            </form>
          </div>
        </div>
      </div>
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

  const { data: documents = [], isLoading } = useQuery({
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
    onError: (err: any) => {
      setUploadProgress(null)
      const msg = err.response?.data?.detail ?? err.message ?? 'Upload failed'
      setUploadError(msg)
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
      {isLoading ? (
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

