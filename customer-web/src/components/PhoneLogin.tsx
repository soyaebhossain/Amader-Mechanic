'use client';

import React, { useState } from 'react';
import { KeyRound, Loader2, Phone } from 'lucide-react';
import { api, ApiUser, auth, errorMessage } from '@/lib/api';

interface Props {
  title?: string;
  subtitle?: string;
  onLoggedIn?: (user: ApiUser) => void;
}

/** Two-step phone number + SMS OTP login. */
export default function PhoneLogin({ title = 'মোবাইল নম্বর দিয়ে লগইন', subtitle, onLoggedIn }: Props) {
  const [step, setStep] = useState<'phone' | 'otp'>('phone');
  const [phone, setPhone] = useState('');
  const [name, setName] = useState('');
  const [otp, setOtp] = useState('');
  const [maskedPhone, setMaskedPhone] = useState('');
  const [debugOtp, setDebugOtp] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const requestOtp = async (e?: React.FormEvent) => {
    e?.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const res = await api<{ masked_phone: string; debug_otp?: string }>('/accounts/otp/request/', {
        method: 'POST',
        json: { phone_number: phone },
      });
      setMaskedPhone(res.masked_phone);
      setDebugOtp(res.debug_otp ?? null);
      setStep('otp');
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  const verifyOtp = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const res = await api<{ access: string; refresh: string; user: ApiUser }>('/accounts/otp/verify/', {
        method: 'POST',
        json: { phone_number: phone, otp, full_name: name },
      });
      auth.save(res.access, res.refresh, res.user);
      onLoggedIn?.(res.user);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  const inputCls =
    'w-full text-sm border border-slate-200 rounded-xl pl-9 pr-3.5 py-2.5 bg-slate-50 focus:outline-none focus:border-teal-500 font-medium';

  return (
    <div className="bg-white rounded-3xl p-6 sm:p-8 border border-slate-200 shadow-sm max-w-md mx-auto">
      <h2 className="text-lg font-black text-slate-900">{title}</h2>
      <p className="text-xs text-slate-500 mt-1 mb-5">
        {subtitle || 'আপনার মোবাইলে একটি ৬ সংখ্যার কোড পাঠানো হবে। কোনো পাসওয়ার্ড লাগবে না।'}
      </p>

      {step === 'phone' ? (
        <form onSubmit={requestOtp} className="space-y-3">
          <div className="relative">
            <input
              type="tel"
              required
              inputMode="tel"
              autoComplete="tel"
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              placeholder="01XXXXXXXXX"
              className={inputCls}
            />
            <Phone className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
          </div>
          <input
            type="text"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="আপনার নাম (প্রথমবার হলে)"
            className="w-full text-sm border border-slate-200 rounded-xl px-3.5 py-2.5 bg-slate-50 focus:outline-none focus:border-teal-500"
          />
          <button
            type="submit"
            disabled={loading}
            className="w-full flex items-center justify-center gap-2 bg-teal-600 hover:bg-teal-700 text-white font-extrabold py-3 rounded-xl transition disabled:bg-slate-400"
          >
            {loading && <Loader2 className="w-4 h-4 animate-spin" />}
            কোড পাঠান
          </button>
        </form>
      ) : (
        <form onSubmit={verifyOtp} className="space-y-3">
          <p className="text-xs text-slate-600">
            <span className="font-bold">{maskedPhone}</span> নম্বরে কোড পাঠানো হয়েছে।
          </p>
          {debugOtp && (
            <p className="text-[11px] font-semibold text-amber-800 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2">
              টেস্ট মোড: কোড হলো {debugOtp}
            </p>
          )}
          <div className="relative">
            <input
              type="text"
              required
              inputMode="numeric"
              autoComplete="one-time-code"
              pattern="\d{6}"
              maxLength={6}
              value={otp}
              onChange={(e) => setOtp(e.target.value.replace(/\D/g, ''))}
              placeholder="৬ সংখ্যার কোড"
              className={`${inputCls} tracking-[0.4em]`}
            />
            <KeyRound className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
          </div>
          <button
            type="submit"
            disabled={loading || otp.length !== 6}
            className="w-full flex items-center justify-center gap-2 bg-teal-600 hover:bg-teal-700 text-white font-extrabold py-3 rounded-xl transition disabled:bg-slate-400"
          >
            {loading && <Loader2 className="w-4 h-4 animate-spin" />}
            লগইন করুন
          </button>
          <div className="flex justify-between text-xs">
            <button type="button" onClick={() => setStep('phone')} className="text-slate-500 hover:text-slate-700">
              নম্বর পরিবর্তন
            </button>
            <button type="button" onClick={() => requestOtp()} disabled={loading} className="text-teal-700 font-bold">
              আবার কোড পাঠান
            </button>
          </div>
        </form>
      )}

      {error && (
        <p className="mt-3 text-xs font-semibold text-red-700 bg-red-50 border border-red-200 rounded-lg px-3 py-2">{error}</p>
      )}
    </div>
  );
}
