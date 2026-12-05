import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { apiClient } from '../api/client';
import { ServiceRequest } from '../types/request';
import { ApiQuote, ApiServiceRequest, toServiceRequest } from '../api/adapters';

export const REQUEST_KEYS = {
  active: ['customer', 'active-request'] as const,
  history: ['customer', 'request-history'] as const,
};

export const useActiveRequest = () => {
  return useQuery<ServiceRequest | null>({
    queryKey: REQUEST_KEYS.active,
    queryFn: async () => {
      // 204 No Content = the customer has no open request
      const res = await apiClient.get<ApiServiceRequest | ''>('/service-requests/me/active/');
      if (res.status === 204 || !res.data) return null;
      const { data: quotes } = await apiClient.get<ApiQuote[]>('/quotes/');
      return toServiceRequest(res.data, quotes);
    },
    refetchInterval: (query) => {
      const activeStatus = query.state.data?.status;
      // Auto-poll every 4 seconds during live progress states
      if (
        activeStatus &&
        ['requested', 'matching', 'assigned', 'en_route', 'arrived', 'inspection', 'awaiting_quote_approval', 'in_progress', 'awaiting_payment'].includes(
          activeStatus
        )
      ) {
        return 4000;
      }
      return false;
    },
  });
};

export const useApproveQuote = () => {
  const qc = useQueryClient();

  return useMutation<{ message: string }, Error, { quoteId: string }>({
    mutationFn: async ({ quoteId }) => {
      const { data } = await apiClient.post(`/quotes/${quoteId}/approve/`);
      return data;
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: REQUEST_KEYS.active });
    },
  });
};

export const useRejectQuote = () => {
  const qc = useQueryClient();

  return useMutation<{ message: string }, Error, { quoteId: string; reason: string }>({
    mutationFn: async ({ quoteId, reason }) => {
      const { data } = await apiClient.post(`/quotes/${quoteId}/reject/`, { reason });
      return data;
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: REQUEST_KEYS.active });
    },
  });
};

export const useInitiateCheckout = () => {
  const qc = useQueryClient();

  return useMutation<
    { checkout_url?: string; payment_intent_id: string; message?: string },
    Error,
    { requestId: string; provider: 'BKASH' | 'NAGAD' | 'SSLCOMMERZ' | 'CASH' }
  >({
    mutationFn: async ({ requestId, provider }) => {
      const { data } = await apiClient.post('/payments/checkout/initiate/', {
        service_request_id: requestId,
        provider,
        callback_url: 'amader-mechanic://payment-callback',
      });
      // The API returns the gateway page as redirect_url
      return { ...data, checkout_url: data.redirect_url ?? data.checkout_url };
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: REQUEST_KEYS.active });
    },
  });
};
