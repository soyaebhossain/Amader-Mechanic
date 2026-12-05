'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { ArrowRight, Loader2, MapPin, Plus } from 'lucide-react';
import { api, errorMessage, ServiceRequest, STATUS_LABELS } from '@/lib/api';
import { useAuth } from '@/lib/useAuth';
import PhoneLogin from '@/components/PhoneLogin';

export default function MyRequestsPage() {
  const { user, ready } = useAuth();
  const [items, setItems] = useState<ServiceRequest[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!user) return;
    api<ServiceRequest[]>('/service-requests/')
      .then(setItems)
      .catch((e) => setError(errorMessage(e)));
  }, [user]);

  if (!ready) return null;
  if (!user) {
    return (
      <div className="max-w-4xl mx-auto px-4 py-16">
        <PhoneLogin subtitle="আপনার রিকোয়েস্টগুলো দেখতে লগইন করুন।" />
      </div>
    );
  }

  return (
    <div className="max-w-3xl mx-auto px-4 py-10 sm:py-14">
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-2xl font-black text-slate-900">আমার রিকোয়েস্ট</h1>
        <Link href="/request" className="flex items-center gap-1.5 bg-teal-600 hover:bg-teal-700 text-white text-sm font-bold px-4 py-2 rounded-xl">
          <Plus className="w-4 h-4" /> নতুন রিকোয়েস্ট
        </Link>
      </div>
      {error && <p className="text-sm text-red-700">{error}</p>}
      {!items && !error && <Loader2 className="w-6 h-6 animate-spin text-teal-600 mx-auto" />}
      {items && items.length === 0 && (
        <p className="text-sm text-slate-500 bg-white border border-slate-200 rounded-2xl p-6 text-center">
          এখনো কোনো রিকোয়েস্ট নেই।
        </p>
      )}
      <div className="space-y-3">
        {items?.map((r) => (
          <Link
            key={r.id}
            href={`/tracking/${r.id}`}
            className="block bg-white border border-slate-200 hover:border-teal-400 rounded-2xl p-4 transition"
          >
            <div className="flex items-center justify-between gap-3">
              <div className="min-w-0">
                <div className="text-sm font-bold text-slate-900">{r.service_name || 'রোডসাইড সহায়তা'}</div>
                <div className="text-xs text-slate-500 flex items-center gap-1 mt-1 truncate">
                  <MapPin className="w-3.5 h-3.5 shrink-0" /> {r.pickup_address}
                </div>
                <div className="text-[11px] text-slate-400 mt-1">{new Date(r.created_at).toLocaleString('bn-BD')}</div>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                <span className="text-[11px] font-bold px-2 py-1 rounded-full bg-teal-50 text-teal-800 border border-teal-200">
                  {STATUS_LABELS[r.status] || r.status}
                </span>
                <ArrowRight className="w-4 h-4 text-slate-400" />
              </div>
            </div>
          </Link>
        ))}
      </div>
    </div>
  );
}
