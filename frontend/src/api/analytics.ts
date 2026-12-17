import apiClient from './client'
import type { AnalyticsOverview, CashFlowData, ForecastResponse, FinancialInsightsResponse } from '@/types'

export const analyticsApi = {
  overview: (params?: { start_date?: string; end_date?: string }) =>
    apiClient.get<AnalyticsOverview>('/analytics/overview', { params }).then((r) => r.data),

  cashFlow: (params?: { months?: number }) =>
    apiClient.get<CashFlowData>('/analytics/cash-flow', { params }).then((r) => r.data),

  forecast: (params?: { reference_date?: string }) =>
    apiClient.get<ForecastResponse>('/analytics/forecast', { params }).then((r) => r.data),

  insights: (params?: { reference_date?: string }) =>
    apiClient.get<FinancialInsightsResponse>('/analytics/insights', { params }).then((r) => r.data),
}

