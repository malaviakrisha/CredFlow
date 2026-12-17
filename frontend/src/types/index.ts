// ============================================================
// CredFlow TypeScript Types — mirrors backend Pydantic schemas
// All monetary fields are STRINGS (Decimal serialized as string)
// All IDs are STRINGS (UUID serialized as string)
// ============================================================

// ── Auth ──────────────────────────────────────────────────────
export interface User {
  id: string
  email: string
  full_name: string | null
  default_currency: string
  created_at: string
}

export interface LoginPayload {
  email: string
  password: string
}

export interface RegisterPayload {
  email: string
  password: string
  full_name?: string
  default_currency?: string
}

// ── Client ────────────────────────────────────────────────────
export interface Client {
  id: string
  user_id: string
  name: string
  contact_email: string | null
  contact_phone: string | null
  billing_address: string | null
  is_archived: boolean
  created_at: string
  updated_at: string
}

export interface ClientCreate {
  name: string
  contact_email?: string
  contact_phone?: string
  billing_address?: string
}

export interface ClientUpdate {
  name?: string
  contact_email?: string
  contact_phone?: string
  billing_address?: string
  is_archived?: boolean
}

// ── Project ───────────────────────────────────────────────────
export type ProjectStatus = 'active' | 'completed' | 'on_hold' | 'cancelled'

export interface Project {
  id: string
  user_id: string
  client_id: string
  client_name?: string
  name: string
  description: string | null
  status: ProjectStatus
  contract_value: string // Decimal as string
  currency: string
  start_date: string | null
  end_date: string | null
  created_at: string
  updated_at: string
}

export interface ProjectProfitability extends Project {
  total_invoiced: string
  total_received: string
  total_costs_incurred: string
  total_costs_paid: string
  net_cash_flow: string
  profit_margin_percent: string
}

export interface ProjectCreate {
  client_id: string
  name: string
  description?: string
  status?: ProjectStatus
  contract_value: string
  currency?: string
  start_date?: string
  end_date?: string
}

export interface ProjectUpdate {
  name?: string
  description?: string
  status?: ProjectStatus
  contract_value?: string
  start_date?: string
  end_date?: string
}

// ── Invoice ───────────────────────────────────────────────────
export type InvoiceStatus = 'issued' | 'partially_paid' | 'paid' | 'overdue' | 'cancelled'

export interface InvoiceLineItem {
  id?: string
  description: string
  quantity: string
  unit_price: string
  line_total?: string
}

export interface Invoice {
  id: string
  user_id: string
  project_id: string | null
  client_id: string | null
  client_name?: string
  project_name?: string
  invoice_number: string
  issue_date: string
  due_date: string
  status: InvoiceStatus
  subtotal: string
  tax_amount: string
  total_amount: string
  amount_paid: string
  amount_outstanding: string
  currency: string
  notes: string | null
  line_items: InvoiceLineItem[]
  created_at: string
}

export interface InvoiceCreate {
  project_id?: string
  client_id?: string
  invoice_number: string
  issue_date: string
  due_date: string
  currency?: string
  notes?: string
  line_items: InvoiceLineItem[]
}

// ── Payment ───────────────────────────────────────────────────
export type PaymentStatus = 'completed' | 'reversed'

export interface PaymentAllocation {
  invoice_id: string
  allocated_amount: string
}

export interface Payment {
  id: string
  user_id: string
  reference_number: string | null
  amount: string
  payment_date: string
  payment_method: string | null
  status: PaymentStatus
  notes: string | null
  idempotency_key: string | null
  allocations: PaymentAllocation[]
  created_at: string
}

export interface PaymentCreate {
  client_id?: string
  amount: string
  payment_date: string
  payment_method?: string
  reference_number?: string
  notes?: string
  idempotency_key?: string
  allocations?: PaymentAllocation[]
}

// ── Expense ───────────────────────────────────────────────────
export type ExpenseStatus = 'unpaid' | 'partially_paid' | 'paid'
export type ExpenseCategory =
  | 'subcontractor'
  | 'software_license'
  | 'hosting_cloud'
  | 'marketing'
  | 'equipment'
  | 'travel'
  | 'professional_services'
  | 'office_supplies'
  | 'other'

export interface ExpenseProjectAllocation {
  project_id: string
  allocated_amount: string
}

export interface Expense {
  id: string
  user_id: string
  vendor_name: string
  category: ExpenseCategory
  description: string | null
  total_amount: string
  amount_paid: string
  amount_outstanding: string
  status: ExpenseStatus
  incurred_date: string
  currency: string
  project_allocations: ExpenseProjectAllocation[]
  created_at: string
}

export interface ExpenseCreate {
  vendor_name: string
  category: ExpenseCategory
  description?: string
  total_amount: string
  incurred_date: string
  currency?: string
  project_allocations?: ExpenseProjectAllocation[]
}

// ── Analytics ─────────────────────────────────────────────────
export interface ProjectSummary {
  project_id: string
  project_name: string
  client_name: string
  contract_value: string
  total_received: string
  total_costs_paid: string
  net_cash_flow: string
  profit_margin_percent: string
}

export interface AnalyticsOverview {
  total_cash_received: string
  total_costs_paid: string
  net_cash_flow: string
  outstanding_receivables: string
  total_invoiced: string
  active_projects: ProjectSummary[]
  period_start: string | null
  period_end: string | null
}

export interface CashFlowEntry {
  period: string
  cash_received: string
  costs_paid: string
  net_flow: string
}

export interface CashFlowData {
  entries: CashFlowEntry[]
  total_received: string
  total_paid: string
  net_total: string
}

// ── Forecast & Insights ───────────────────────────────────────
export interface MonthlyReceiptHistory {
  period: string
  amount: string
}

export interface ForecastResponse {
  target_period: string
  predicted_receipts: string | null
  confidence_interval_low: string | null
  confidence_interval_high: string | null
  method: string
  history_months_used: number
  has_sufficient_data: boolean
  message: string
  currency: string
  monthly_history: MonthlyReceiptHistory[]
}

export interface FinancialInsight {
  id: string
  category: 'overdue_invoices' | 'client_concentration' | 'low_profit_margin' | string
  severity: 'info' | 'warning' | 'critical'
  title: string
  message: string
  metric_value?: string | null
  action_suggestion: string
  entity_id?: string | null
  entity_type?: string | null
}

export interface FinancialInsightsResponse {
  insights: FinancialInsight[]
  total_insights: number
  critical_count: number
  warning_count: number
  currency: string
}

// ── Documents / OCR ───────────────────────────────────────────
export type DocumentStatus = 'pending' | 'processing' | 'needs_review' | 'confirmed' | 'rejected'
export type DocumentTargetType = 'invoice' | 'expense'

export interface DocumentExtractionOut {
  id: string
  document_id: string
  extracted_data: {
    vendor_name?: string | null
    invoice_number?: string | null
    date?: string | null
    due_date?: string | null
    total_amount?: string | null
    currency?: string | null
    line_items?: InvoiceLineItem[]
    notes?: string | null
    [key: string]: any
  }
  warnings: string[]
  confidence_score?: string | null
  parser_version: string
  confirmed_target_type?: string | null
  confirmed_target_id?: string | null
  confirmed_at?: string | null
  created_at: string
}

export interface Document {
  id: string
  user_id: string
  original_filename: string
  file_size_bytes: number
  mime_type: string
  sha256_hash: string
  status: DocumentStatus
  preview_url?: string | null
  created_at: string
  updated_at: string
  extractions?: DocumentExtractionOut[]
  latest_extraction?: DocumentExtractionOut | null
}

export interface DocumentConfirm {
  target_type: DocumentTargetType
  total_amount: string
  currency: string
  issue_date: string
  notes?: string
  project_id?: string
  invoice_number?: string
  due_date?: string
  items?: InvoiceLineItem[]
  vendor_name?: string
  category?: ExpenseCategory
  allocations?: ExpenseProjectAllocation[]
}

// ── API Response wrappers ─────────────────────────────────────
export interface ApiError {
  error: {
    code: string
    message: string
    details?: unknown
  }
}

export interface PaginatedResponse<T> {
  items: T[]
  total: number
  page: number
  size: number
}

