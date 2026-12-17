import { z } from 'zod'
import apiClient from './client'
import type { AnalyticsOverview, CashFlowData, ForecastResponse, FinancialInsightsResponse } from '@/types'

const period = z.string().regex(/^\d{4}-(0[1-9]|1[0-2])$/)
const civilDate = z.string().regex(/^\d{4}-\d{2}-\d{2}$/)
const amount = z.string().regex(/^-?\d+\.\d{2}$/)
const currency = z.string().regex(/^[A-Z]{3}$/)

const cashFlowSchema: z.ZodType<CashFlowData> = z.object({
  entries: z.array(z.object({
    period,
    cash_received: amount,
    costs_paid: amount,
    net_flow: amount,
    is_partial: z.boolean(),
  })),
  total_cash_received: amount,
  total_costs_paid: amount,
  net_cash_flow: amount,
  currency,
  period_start: civilDate,
  as_of_date: civilDate,
})

const forecastSchema: z.ZodType<ForecastResponse> = z.object({
  target_period: period,
  as_of_date: civilDate,
  predicted_receipts: amount.nullable(),
  variability_low: amount.nullable(),
  variability_high: amount.nullable(),
  method: z.string(),
  history_months_used: z.number().int().min(0).max(3),
  has_sufficient_data: z.boolean(),
  message: z.string(),
  currency,
  coverage_start_period: period.nullable(),
  required_periods: z.array(period).length(3),
  monthly_history: z.array(z.object({ period, amount })).max(3),
})

function decode<T>(schema: z.ZodType<T>, raw: unknown): T {
  const result = schema.safeParse(raw)
  if (!result.success) {
    throw new Error('CredFlow received an unexpected analytics response. Verify that the frontend and backend are on the same version.')
  }
  return result.data
}

export const analyticsApi = {
  overview: (params?: { start_date?: string; end_date?: string }) =>
    apiClient.get<AnalyticsOverview>('/analytics/overview', { params }).then((r) => r.data),

  cashFlow: (params?: { months?: number; reference_date?: string }) =>
    apiClient.get<unknown>('/analytics/cash-flow', { params }).then((r) => {
      const result = decode(cashFlowSchema, r.data)
      if (result.entries.length !== (params?.months ?? 6)) {
        throw new Error('The cash flow response does not contain the requested months.')
      }
      return result
    }),

  forecast: (params?: { reference_date?: string }) =>
    apiClient.get<unknown>('/analytics/forecast', { params }).then((r) => decode(forecastSchema, r.data)),

  insights: (params?: { reference_date?: string }) =>
    apiClient.get<FinancialInsightsResponse>('/analytics/insights', { params }).then((r) => r.data),
}
