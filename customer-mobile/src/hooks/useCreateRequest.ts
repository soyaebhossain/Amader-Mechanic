import { useMutation, useQueryClient } from '@tanstack/react-query';
import { apiClient } from '../api/client';
import { ApiServiceRequest, toServiceRequest } from '../api/adapters';
import { CreateAssistancePayload, ServiceRequest } from '../types/request';
import { REQUEST_KEYS } from './useActiveRequest';

export const useCreateServiceRequest = () => {
  const qc = useQueryClient();

  return useMutation<ServiceRequest, Error, CreateAssistancePayload>({
    mutationFn: async (payload: CreateAssistancePayload) => {
      // The API accepts these field names directly (vehicle_id, service_category_id, pickup_latitude, ...)
      const { data } = await apiClient.post<ApiServiceRequest>('/service-requests/', payload);
      return toServiceRequest(data);
    },
    onSuccess: (newRequest) => {
      qc.setQueryData(REQUEST_KEYS.active, newRequest);
      qc.invalidateQueries({ queryKey: REQUEST_KEYS.active });
    },
  });
};
