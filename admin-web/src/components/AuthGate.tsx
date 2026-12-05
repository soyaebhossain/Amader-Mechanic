'use client';

import React, { useState } from 'react';
import { KeyRound, Loader2, Phone, ShieldAlert, Wrench } from 'lucide-react';
import { api, ApiUser, auth, errorMessage } from '@/lib/api';
import { useAuth } from '@/lib/useAuth';

/** Shows the staff OTP login until a staff user is signed in. */
export default function AuthGate({ children }: { children: React.ReactNode }) {
  const { user, ready, logout } = useAuth();
  if (!ready) return null;
  if (user?.is_staff) return <>{children}</>;
  return (
    <div className="min-h-screen w-full flex items-center justify-center bg-slate-950 p-6">
      <div className="w-full max-w-sm">
        <div className="flex items-center gap-3 mb-6 justify-center">
          <div className="w-10 h-10 rounded-xl bg-teal-500/10 border border-teal-500/20 text-teal-400 flex items-center justify-center">
            <Wrench className="w-5 h-5" />
          </div>
          <div>
            <span className="text-base font-extrabold text-white block">আমাদের মেকানিক</span>
            <span className="text-[10px] text-teal-400 font-bold uppercase tracking-wider">Admin & Dispatch</span>
          </div>
        </div>
        {user && !user.is_staff ? (
          <div className="bg-slate-900 border border-red-500/30 rounded-2xl p-6 text-center space-y-3">
            <ShieldAlert className="w-8 h-8 text-red-400 mx-auto" />
            <p className="text-sm text-slate-200">এই নম্বরটি স্টাফ অ্যাকাউন্ট নয়। অ্যাডমিন প্যানেলে ঢোকার অনুমতি নেই।</p>
            <button onClick={logout} className="text-xs font-bold text-teal-400">অন্য নম্বরে লগইন করুন</button>
          </div>
        ) : (
          <StaffLogin />
        )}
      </div>
    </div>
  );
}

function StaffLogin() {
  const [step, setStep] = useState<'phone' | 'otp'>('phone');
  const [phone, setPhone] = useState('');
  const [otp, setOtp] = useState('');
  const [debugOtp, setDebugOtp] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      if (step === 'phone') {
        const res = await api<{ debug_otp?: string }>('/accounts/otp/request/', {
          method: 'POST',
          json: { phone_number: phone },
        });
        setDebugOtp(res.debug_otp ?? null);
        setStep('otp');
      } else {
        const res = await api<{ access: string; refresh: string; user: ApiUser }>('/accounts/otp/verify/', {
          method: 'POST',
          json: { phone_number: phone, otp },
        });
        auth.save(res.access, res.refresh, res.user);
      }
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  const input =
    'w-full text-sm bg-slate-950 border border-slate-700 rounded-xl pl-9 pr-3 py-2.5 text-white focus:outline-none focus:border-teal-500';
  return (
    <form onSubmit={submit} className="bg-slate-900 border border-slate-800 rounded-2xl p-6 space-y-4">
      <div>
        <h1 className="text-lg font-black text-white">স্টাফ লগইন</h1>
        <p className="text-xs text-slate-400 mt-1">নিবন্ধিত স্টাফ মোবাইল নম্বরে ওটিপি পাঠানো হবে।</p>
      </div>
      {step === 'phone' ? (
        <div className="relative">
          <input className={input} type="tel" required value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="01XXXXXXXXX" />
          <Phone className="w-4 h-4 text-slate-500 absolute left-3 top-3" />
        </div>
      ) : (
        <>
          {debugOtp && <p className="text-[11px] text-amber-300 bg-amber-500/10 rounded-lg px-3 py-2">টেস্ট মোড: কোড {debugOtp}</p>}
          <div className="relative">
            <input
              className={`${input} tracking-[0.4em]`}
              inputMode="numeric"
              maxLength={6}
              required
              value={otp}
              onChange={(e) => setOtp(e.target.value.replace(/\D/g, ''))}
              placeholder="৬ সংখ্যার কোড"
            />
            <KeyRound className="w-4 h-4 text-slate-500 absolute left-3 top-3" />
          </div>
        </>
      )}
      <button
        type="submit"
        disabled={loading}
        className="w-full flex items-center justify-center gap-2 bg-teal-600 hover:bg-teal-500 text-white font-bold py-2.5 rounded-xl disabled:bg-slate-700"
      >
        {loading && <Loader2 className="w-4 h-4 animate-spin" />}
        {step === 'phone' ? 'কোড পাঠান' : 'লগইন'}
      </button>
      {step === 'otp' && (
        <button type="button" onClick={() => setStep('phone')} className="text-xs text-slate-400 w-full">
          নম্বর পরিবর্তন
        </button>
      )}
      {error && <p className="text-xs text-red-300 bg-red-500/10 rounded-lg px-3 py-2">{error}</p>}
    </form>
  );
}
