import { useQuery } from '@tanstack/react-query';
import { apiClient } from '../api/client';
import { ApiServiceItem, toServiceCategory } from '../api/adapters';
import { ServiceCategory } from '../types/service';

export const SERVICE_KEYS = {
  categories: ['service-catalog', 'categories'] as const,
};

export const useServiceCategories = () => {
  return useQuery<ServiceCategory[]>({
    queryKey: SERVICE_KEYS.categories,
    queryFn: async () => {
      const { data } = await apiClient.get<ApiServiceItem[]>('/catalog/services/');
      return data.map(toServiceCategory);
    },
    staleTime: 1000 * 60 * 30,
  });
};
