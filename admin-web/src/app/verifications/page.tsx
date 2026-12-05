'use client';

import React, { useCallback, useEffect, useState } from 'react';
import { BadgeCheck, Check, Loader2, Phone, ShieldAlert, X } from 'lucide-react';
import { api, errorMessage, Provider, toBnDigits } from '@/lib/api';

const TABS = [
  { key: 'pending', label: 'পেন্ডিং' },
  { key: 'verified', label: 'ভেরিফায়েড' },
  { key: 'suspended', label: 'স্থগিত' },
] as const;

export default function VerificationReviewPage() {
  const [tab, setTab] = useState<(typeof TABS)[number]['key']>('pending');
  const [providers, setProviders] = useState<Provider[] | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    setProviders(null);
    api<Provider[]>(`/providers/?verification_status=${tab}`)
      .then(setProviders)
      .catch((e) => setError(errorMessage(e)));
  }, [tab]);

  useEffect(load, [load]);

  const setStatus = async (id: string, verification_status: string) => {
    setBusy(id);
    setError(null);
    try {
      await api(`/providers/${id}/verify/`, { method: 'POST', json: { verification_status } });
      setProviders((prev) => prev?.filter((p) => p.id !== id) ?? null);
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-black text-white flex items-center gap-2">
          <BadgeCheck className="w-6 h-6 text-emerald-400" /> মেকানিক ভেরিফিকেশন (KYC)
        </h1>
        <p className="text-xs text-slate-400 mt-1">
          অ্যাপ থেকে নিবন্ধন করা মেকানিকরা অনুমোদন না পাওয়া পর্যন্ত অনলাইনে আসতে বা কাজ পেতে পারেন না।
        </p>
      </div>

      <div className="flex gap-2">
        {TABS.map((t) => (
          <button
            key={t.key}
            onClick={() => setTab(t.key)}
            className={`px-4 py-2 rounded-xl text-xs font-bold border ${
              tab === t.key ? 'bg-teal-600/10 text-teal-300 border-teal-500/30' : 'text-slate-400 border-slate-800 hover:bg-slate-900'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {error && <p className="text-xs text-red-300 bg-red-500/10 rounded-lg px-3 py-2">{error}</p>}
      {!providers && <Loader2 className="w-6 h-6 animate-spin text-teal-400" />}
      {providers?.length === 0 && (
        <p className="text-sm text-slate-500 bg-slate-900 border border-slate-800 rounded-2xl p-8 text-center">এই তালিকায় কেউ নেই।</p>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {providers?.map((p) => (
          <div key={p.id} className="bg-slate-900 border border-slate-800 rounded-2xl p-5 space-y-4">
            <div className="flex items-start justify-between gap-3">
              <div>
                <h3 className="text-base font-extrabold text-white">{p.user.full_name || 'নাম দেওয়া হয়নি'}</h3>
                <p className="text-xs text-slate-400 flex items-center gap-1 mt-1">
                  <Phone className="w-3.5 h-3.5" /> {p.user.phone_number}
                </p>
              </div>
              <span className="text-[10px] font-bold px-2 py-1 rounded-full bg-slate-800 text-slate-300 uppercase">{p.provider_type}</span>
            </div>
            <div className="grid grid-cols-3 gap-2 text-[11px]">
              <div className="bg-slate-950 rounded-xl p-2.5">
                <div className="text-slate-500">রেটিং</div>
                <div className="text-white font-bold">{toBnDigits(Number(p.rating).toFixed(1))}</div>
              </div>
              <div className="bg-slate-950 rounded-xl p-2.5">
                <div className="text-slate-500">সার্ভিস রেডিয়াস</div>
                <div className="text-white font-bold">{toBnDigits(Number(p.service_radius_km))} কিমি</div>
              </div>
              <div className="bg-slate-950 rounded-xl p-2.5">
                <div className="text-slate-500">অনলাইন</div>
                <div className="text-white font-bold">{p.is_online ? 'হ্যাঁ' : 'না'}</div>
              </div>
            </div>
            <div className="flex gap-2">
              {p.verification_status !== 'verified' && (
                <button
                  onClick={() => setStatus(p.id, 'verified')}
                  disabled={busy === p.id}
                  className="flex-1 flex items-center justify-center gap-1.5 bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-bold py-2.5 rounded-xl disabled:opacity-50"
                >
                  <Check className="w-4 h-4" /> অনুমোদন দিন
                </button>
              )}
              {p.verification_status !== 'suspended' && (
                <button
                  onClick={() => setStatus(p.id, 'suspended')}
                  disabled={busy === p.id}
                  className="flex-1 flex items-center justify-center gap-1.5 border border-red-500/40 text-red-300 hover:bg-red-500/10 text-xs font-bold py-2.5 rounded-xl disabled:opacity-50"
                >
                  {p.verification_status === 'verified' ? <ShieldAlert className="w-4 h-4" /> : <X className="w-4 h-4" />}
                  {p.verification_status === 'verified' ? 'স্থগিত করুন' : 'প্রত্যাখ্যান'}
                </button>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
