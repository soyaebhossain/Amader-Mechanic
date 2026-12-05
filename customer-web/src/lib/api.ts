'use client';

/**
 * Small fetch wrapper for the Amader Mechanic API.
 * Stores JWT tokens in localStorage and refreshes the access token once on a 401.
 */
export const API_URL = (process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api/v1').replace(/\/$/, '');

const ACCESS_KEY = 'am_access';
const REFRESH_KEY = 'am_refresh';
const USER_KEY = 'am_user';

export interface ApiUser {
  id: string;
  phone_number: string;
  full_name: string;
  is_staff: boolean;
  is_provider: boolean;
}

export class ApiError extends Error {
  status: number;
  data: unknown;
  constructor(status: number, message: string, data: unknown) {
    super(message);
    this.status = status;
    this.data = data;
  }
}

const isBrowser = () => typeof window !== 'undefined';

export const auth = {
  getAccess: () => (isBrowser() ? localStorage.getItem(ACCESS_KEY) : null),
  getRefresh: () => (isBrowser() ? localStorage.getItem(REFRESH_KEY) : null),
  getUser: (): ApiUser | null => {
    if (!isBrowser()) return null;
    try {
      return JSON.parse(localStorage.getItem(USER_KEY) || 'null');
    } catch {
      return null;
    }
  },
  save: (access: string, refresh: string | null, user?: ApiUser) => {
    localStorage.setItem(ACCESS_KEY, access);
    if (refresh) localStorage.setItem(REFRESH_KEY, refresh);
    if (user) localStorage.setItem(USER_KEY, JSON.stringify(user));
    window.dispatchEvent(new Event('am-auth-changed'));
  },
  clear: () => {
    localStorage.removeItem(ACCESS_KEY);
    localStorage.removeItem(REFRESH_KEY);
    localStorage.removeItem(USER_KEY);
    window.dispatchEvent(new Event('am-auth-changed'));
  },
};

/** Turns a DRF error body into one readable (Bangla) sentence. */
export function errorMessage(err: unknown): string {
  if (err instanceof ApiError) {
    const d = err.data as Record<string, unknown> | undefined;
    if (d && typeof d === 'object') {
      if (typeof d.detail === 'string') return d.detail;
      if (typeof d.error === 'string') return d.error;
      const first = Object.values(d)[0];
      if (Array.isArray(first) && typeof first[0] === 'string') return first[0];
      if (typeof first === 'string') return first;
    }
    if (err.status === 0) return 'সার্ভারের সাথে যোগাযোগ করা যাচ্ছে না। ইন্টারনেট সংযোগ দেখুন।';
    return `কিছু একটা সমস্যা হয়েছে (${err.status})।`;
  }
  return 'কিছু একটা সমস্যা হয়েছে।';
}

async function refreshAccess(): Promise<string | null> {
  const refresh = auth.getRefresh();
  if (!refresh) return null;
  const res = await fetch(`${API_URL}/accounts/token/refresh/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ refresh }),
  });
  if (!res.ok) {
    auth.clear();
    return null;
  }
  const data = await res.json();
  auth.save(data.access, data.refresh || refresh);
  return data.access;
}

export async function api<T = unknown>(path: string, options: RequestInit & { json?: unknown } = {}): Promise<T> {
  const { json, headers, ...rest } = options;
  const doFetch = (token: string | null) =>
    fetch(`${API_URL}${path}`, {
      ...rest,
      headers: {
        Accept: 'application/json',
        ...(json !== undefined ? { 'Content-Type': 'application/json' } : {}),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...headers,
      },
      body: json !== undefined ? JSON.stringify(json) : rest.body,
    });

  let res: Response;
  try {
    res = await doFetch(auth.getAccess());
    if (res.status === 401 && auth.getRefresh()) {
      const fresh = await refreshAccess();
      if (fresh) res = await doFetch(fresh);
    }
  } catch {
    throw new ApiError(0, 'network', null);
  }

  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, 'request failed', data);
  return data as T;
}

// ---- Shared API types -----------------------------------------------------

export interface ServiceItem {
  id: string;
  code: string;
  name: string;
  description: string;
  base_price: string;
}

export interface ProviderSummary {
  id: string;
  provider_type: string;
  rating: string;
  latitude: number | null;
  longitude: number | null;
  user: { id: string; full_name: string; phone_number: string };
}

export interface StatusEvent {
  id: string;
  from_status: string;
  to_status: string;
  reason: string;
  timestamp: string;
}

export interface ServiceRequest {
  id: string;
  status: string;
  urgency: string;
  service_name: string | null;
  vehicle_plate: string | null;
  pickup_address: string;
  pickup_landmark: string;
  problem_description: string;
  location: { latitude: number; longitude: number } | null;
  assigned_provider: ProviderSummary | null;
  status_events: StatusEvent[];
  created_at: string;
  updated_at: string;
}

export interface Quote {
  id: string;
  service_request: string;
  provider_name: string;
  provider_phone: string;
  estimated_labor_cost: string;
  estimated_parts_cost: string;
  total_amount: string;
  breakdown_notes: string;
  status: 'draft' | 'submitted' | 'approved' | 'rejected';
  created_at: string;
}

export const STATUS_LABELS: Record<string, string> = {
  requested: 'রিকোয়েস্ট গ্রহণ করা হয়েছে',
  matching: 'কাছের মেকানিক খোঁজা হচ্ছে',
  assigned: 'মেকানিক নিযুক্ত হয়েছে',
  en_route: 'মেকানিক রওনা হয়েছেন',
  arrived: 'মেকানিক পৌঁছেছেন',
  inspection: 'গাড়ি পরীক্ষা করা হচ্ছে',
  awaiting_quote_approval: 'খরচের হিসাব অনুমোদনের অপেক্ষায়',
  in_progress: 'মেরামত চলছে',
  awaiting_payment: 'পেমেন্টের অপেক্ষায়',
  completed: 'সম্পন্ন হয়েছে',
  cancelled: 'বাতিল করা হয়েছে',
};

export const toBnDigits = (value: string | number) =>
  String(value).replace(/[0-9]/g, (d) => '০১২৩৪৫৬৭৮৯'[Number(d)]);
