import { apiClient } from './client';
import { tokenStorage } from './tokenStorage';

export interface OtpRequestResult {
  phone_number: string;
  masked_phone: string;
  expires_in_seconds: number;
  resend_after_seconds: number;
  debug_otp?: string;
}

export const authApi = {
  async requestOtp(phone: string): Promise<OtpRequestResult> {
    const { data } = await apiClient.post<OtpRequestResult>('/accounts/otp/request/', { phone_number: phone });
    return data;
  },
  async verifyOtp(phone: string, otp: string, fullName?: string) {
    const { data } = await apiClient.post<{ access: string; refresh: string; is_new_user: boolean }>(
      '/accounts/otp/verify/',
      { phone_number: phone, otp, full_name: fullName || '' },
    );
    await tokenStorage.setTokens(data.access, data.refresh);
    return data;
  },
  logout: () => tokenStorage.clearTokens(),
};

/** Readable (Bangla) message from an axios error. */
export const apiErrorMessage = (err: any): string => {
  const d = err?.response?.data;
  if (d && typeof d === 'object') {
    if (typeof d.detail === 'string') return d.detail;
    if (typeof d.error === 'string') return d.error;
    const first = Object.values(d)[0];
    if (Array.isArray(first) && typeof first[0] === 'string') return first[0];
  }
  if (!err?.response) return 'সার্ভারের সাথে যোগাযোগ করা যাচ্ছে না। ইন্টারনেট সংযোগ দেখুন।';
  return 'কিছু একটা সমস্যা হয়েছে। আবার চেষ্টা করুন।';
};
