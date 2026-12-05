import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { apiClient } from '../api/client';
import { ApiVehicle, fromVehiclePayload, toVehicle } from '../api/adapters';
import { CustomerVehicle, CreateVehiclePayload } from '../types/vehicle';

export const VEHICLE_KEYS = {
  all: ['customer', 'vehicles'] as const,
};

export const useCustomerVehicles = () => {
  return useQuery<CustomerVehicle[]>({
    queryKey: VEHICLE_KEYS.all,
    queryFn: async () => {
      const { data } = await apiClient.get<ApiVehicle[]>('/vehicles/');
      return data.map(toVehicle);
    },
  });
};

export const useCreateVehicle = () => {
  const qc = useQueryClient();

  return useMutation<CustomerVehicle, Error, CreateVehiclePayload>({
    mutationFn: async (payload: CreateVehiclePayload) => {
      const { data } = await apiClient.post<ApiVehicle>('/vehicles/', fromVehiclePayload(payload));
      return toVehicle(data);
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: VEHICLE_KEYS.all });
    },
  });
};
