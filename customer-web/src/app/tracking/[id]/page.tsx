'use client';

import React, { useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import {
  ArrowLeft,
  CheckCircle2,
  Clock,
  CreditCard,
  Loader2,
  MapPin,
  Navigation,
  PhoneCall,
  RefreshCw,
  ShieldCheck,
  Star,
  XCircle,
} from 'lucide-react';
import { api, errorMessage, Quote, ServiceRequest, STATUS_LABELS, toBnDigits } from '@/lib/api';
import { useAuth } from '@/lib/useAuth';
import PhoneLogin from '@/components/PhoneLogin';

const STEPS: Array<{ label: string; statuses: string[] }> = [
  { label: 'অনুরোধ গ্রহণ', statuses: ['requested', 'matching'] },
  { label: 'মেকানিক আসছেন', statuses: ['assigned', 'en_route', 'arrived'] },
  { label: 'পরিদর্শন ও কোটেশন', statuses: ['inspection', 'awaiting_quote_approval', 'in_progress'] },
  { label: 'সম্পন্ন ও পেমেন্ট', statuses: ['awaiting_payment', 'completed'] },
];
const CANCELLABLE = ['requested', 'matching', 'assigned', 'en_route'];
const POLL_MS = 10000;

const distanceKm = (a: { latitude: number; longitude: number }, b: { latitude: number; longitude: number }) => {
  const R = 6371;
  const dLat = ((b.latitude - a.latitude) * Math.PI) / 180;
  const dLng = ((b.longitude - a.longitude) * Math.PI) / 180;
  const x =
    Math.sin(dLat / 2) ** 2 +
    Math.cos((a.latitude * Math.PI) / 180) * Math.cos((b.latitude * Math.PI) / 180) * Math.sin(dLng / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(x));
};

const money = (v: string | number) => `৳ ${toBnDigits(Number(v).toLocaleString('en-IN'))}`;

export default function TrackingPage({ params }: { params: { id: string } }) {
  const { user, ready } = useAuth();
  const [req, setReq] = useState<ServiceRequest | null>(null);
  const [quotes, setQuotes] = useState<Quote[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [r, q] = await Promise.all([
        api<ServiceRequest>(`/service-requests/${params.id}/`),
        api<Quote[]>('/quotes/'),
      ]);
      setReq(r);
      setQuotes(q.filter((x) => x.service_request === params.id && x.status !== 'draft'));
      setError(null);
    } catch (err) {
      setError(errorMessage(err));
    }
  }, [params.id]);

  useEffect(() => {
    if (!user) return;
    load();
    const t = setInterval(load, POLL_MS);
    return () => clearInterval(t);
  }, [user, load]);

  const act = async (key: string, fn: () => Promise<unknown>) => {
    setBusy(key);
    setActionError(null);
    try {
      await fn();
      await load();
    } catch (err) {
      setActionError(errorMessage(err));
    } finally {
      setBusy(null);
    }
  };

  const cancel = () =>
    act('cancel', () =>
      api(`/service-requests/${params.id}/transition/`, {
        method: 'POST',
        json: { status: 'cancelled', reason: 'গ্রাহক বাতিল করেছেন' },
      }),
    );
  const decideQuote = (id: string, decision: 'approve' | 'reject') =>
    act(decision, () => api(`/quotes/${id}/${decision}/`, { method: 'POST', json: {} }));
  const pay = (provider: 'BKASH' | 'NAGAD' | 'SSLCOMMERZ') =>
    act(`pay-${provider}`, async () => {
      const res = await api<{ redirect_url?: string }>('/payments/checkout/initiate/', {
        method: 'POST',
        json: {
          service_request_id: params.id,
          provider,
          callback_url: `${window.location.origin}/tracking/${params.id}`,
        },
      });
      if (res.redirect_url) window.location.href = res.redirect_url;
    });

  if (ready && !user) {
    return (
      <div className="max-w-4xl mx-auto px-4 py-16">
        <PhoneLogin subtitle="রিকোয়েস্টের অবস্থা দেখতে লগইন করুন।" />
      </div>
    );
  }

  if (error && !req) {
    return (
      <div className="max-w-xl mx-auto px-4 py-16 text-center space-y-4">
        <XCircle className="w-10 h-10 text-red-500 mx-auto" />
        <p className="text-sm text-slate-700">{error}</p>
        <Link href="/my-requests" className="text-sm font-bold text-teal-700">আমার রিকোয়েস্টে ফিরে যান</Link>
      </div>
    );
  }

  if (!req) {
    return (
      <div className="py-24 flex justify-center">
        <Loader2 className="w-8 h-8 animate-spin text-teal-600" />
      </div>
    );
  }

  const stepIndex = STEPS.findIndex((s) => s.statuses.includes(req.status));
  const provider = req.assigned_provider;
  const providerDistance =
    provider?.latitude != null && provider?.longitude != null && req.location
      ? distanceKm(req.location, { latitude: provider.latitude, longitude: provider.longitude })
      : null;
  const activeQuote = quotes[0];
  const isCancelled = req.status === 'cancelled';
  const isDone = req.status === 'completed';

  return (
    <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 py-10 sm:py-16 space-y-8">
      <div className="flex items-center justify-between">
        <Link href="/my-requests" className="inline-flex items-center gap-1.5 text-xs font-bold text-slate-500 hover:text-teal-600 transition">
          <ArrowLeft className="w-4 h-4" />
          আমার রিকোয়েস্ট
        </Link>
        <button onClick={load} className="inline-flex items-center gap-1 text-xs font-bold text-slate-500 hover:text-teal-600">
          <RefreshCw className="w-3.5 h-3.5" /> রিফ্রেশ
        </button>
      </div>

      <div className="bg-white rounded-3xl p-6 sm:p-8 border border-slate-200 shadow-sm space-y-6">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between pb-6 border-b border-slate-100 gap-4">
          <div>
            <span className="text-xs font-bold text-teal-600">অনুরোধ নম্বর: {req.id.slice(0, 8).toUpperCase()}</span>
            <h1 className="text-xl sm:text-2xl font-black text-slate-900 mt-1">{req.service_name || 'রোডসাইড সহায়তা'}</h1>
            <p className="text-xs text-slate-500 mt-0.5 flex items-center gap-1">
              <MapPin className="w-3.5 h-3.5" /> {req.pickup_address}
              {req.pickup_landmark ? ` (${req.pickup_landmark})` : ''}
            </p>
          </div>
          <div
            className={`flex items-center gap-2 px-3.5 py-1.5 rounded-full border text-xs font-extrabold w-fit ${
              isCancelled
                ? 'bg-red-50 border-red-200 text-red-800'
                : isDone
                  ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                  : 'bg-teal-50 border-teal-200 text-teal-800'
            }`}
          >
            {!isCancelled && !isDone && <span className="w-2 h-2 rounded-full bg-teal-500 animate-pulse" />}
            {STATUS_LABELS[req.status] || req.status}
          </div>
        </div>

        {!isCancelled && (
          <div className="grid grid-cols-4 gap-2 text-center pt-2">
            {STEPS.map((step, i) => {
              const done = i < stepIndex || isDone;
              const current = i === stepIndex && !isDone;
              return (
                <div key={step.label} className="space-y-1.5">
                  <div
                    className={`w-7 h-7 rounded-full text-xs font-bold flex items-center justify-center mx-auto ${
                      done || current ? 'bg-teal-600 text-white' : 'bg-slate-200 text-slate-500'
                    }`}
                  >
                    {done ? '✓' : toBnDigits(i + 1)}
                  </div>
                  <div className={`text-[11px] ${current ? 'font-bold text-teal-700' : done ? 'font-bold text-slate-900' : 'text-slate-500'}`}>
                    {step.label}
                  </div>
                </div>
              );
            })}
          </div>
        )}

        {provider ? (
          <div className="bg-slate-50 rounded-2xl p-5 border border-slate-200 flex flex-col sm:flex-row items-center justify-between gap-4">
            <div className="flex items-center gap-4">
              <div className="w-14 h-14 rounded-2xl bg-teal-100 text-teal-700 flex items-center justify-center font-black text-xl">
                {(provider.user.full_name || 'মে').slice(0, 1)}
              </div>
              <div>
                <div className="flex items-center gap-2">
                  <h4 className="font-extrabold text-slate-900 text-base">{provider.user.full_name || 'মেকানিক'}</h4>
                  <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800">ভেরিফায়েড</span>
                </div>
                <div className="flex items-center gap-2 text-xs text-slate-500 mt-1">
                  <span className="flex items-center gap-1 text-amber-600 font-bold">
                    <Star className="w-3.5 h-3.5 fill-amber-500 text-amber-500" /> {toBnDigits(Number(provider.rating).toFixed(1))}
                  </span>
                  {providerDistance != null && (
                    <span className="flex items-center gap-1">
                      <Navigation className="w-3.5 h-3.5" /> {toBnDigits(providerDistance.toFixed(1))} কিমি দূরে
                    </span>
                  )}
                </div>
              </div>
            </div>
            <a
              href={`tel:${provider.user.phone_number}`}
              className="w-full sm:w-auto flex items-center justify-center gap-2 bg-teal-600 hover:bg-teal-700 text-white font-bold text-sm px-5 py-2.5 rounded-xl shadow-sm transition"
            >
              <PhoneCall className="w-4 h-4" />
              কল করুন ({provider.user.phone_number.replace('+88', '')})
            </a>
          </div>
        ) : (
          !isCancelled && (
            <div className="border border-slate-200 rounded-2xl p-4 bg-slate-900 text-white flex items-center gap-3">
              <div className="w-10 h-10 rounded-xl bg-teal-500/20 text-teal-400 flex items-center justify-center">
                <Clock className="w-5 h-5" />
              </div>
              <div>
                <div className="text-sm font-extrabold">কাছের ভেরিফায়েড মেকানিকদের জানানো হয়েছে</div>
                <div className="text-xs text-slate-400">কেউ গ্রহণ করলেই এখানে তাঁর নাম ও নম্বর দেখাবে। পেজটি নিজে থেকেই আপডেট হয়।</div>
              </div>
            </div>
          )
        )}

        {CANCELLABLE.includes(req.status) && (
          <button
            onClick={cancel}
            disabled={busy !== null}
            className="text-xs font-bold text-red-700 hover:text-red-800 flex items-center gap-1.5 disabled:opacity-50"
          >
            {busy === 'cancel' ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <XCircle className="w-3.5 h-3.5" />}
            রিকোয়েস্ট বাতিল করুন
          </button>
        )}
      </div>

      {activeQuote && (
        <div className="bg-white rounded-3xl p-6 sm:p-8 border border-slate-200 shadow-sm space-y-5">
          <div className="flex items-center justify-between">
            <h3 className="text-lg font-extrabold text-slate-900">কাজের কোটেশন</h3>
            <span className="text-xs font-semibold px-2.5 py-1 rounded-md bg-amber-50 text-amber-800 border border-amber-200">
              {{ submitted: 'অনুমোদনের অপেক্ষায়', approved: 'অনুমোদিত', rejected: 'বাতিল', draft: 'খসড়া' }[activeQuote.status]}
            </span>
          </div>
          <div className="divide-y divide-slate-100 text-sm">
            <div className="flex justify-between py-2"><span className="text-slate-600">মজুরি</span><span className="font-bold">{money(activeQuote.estimated_labor_cost)}</span></div>
            <div className="flex justify-between py-2"><span className="text-slate-600">যন্ত্রাংশ</span><span className="font-bold">{money(activeQuote.estimated_parts_cost)}</span></div>
            <div className="flex justify-between py-3 text-base"><span className="font-extrabold">মোট</span><span className="font-black text-teal-700">{money(activeQuote.total_amount)}</span></div>
          </div>
          {activeQuote.breakdown_notes && <p className="text-xs text-slate-500 bg-slate-50 rounded-xl p-3">{activeQuote.breakdown_notes}</p>}
          {activeQuote.status === 'submitted' && (
            <div className="flex flex-col sm:flex-row gap-3">
              <button
                onClick={() => decideQuote(activeQuote.id, 'approve')}
                disabled={busy !== null}
                className="flex-1 flex items-center justify-center gap-2 bg-teal-600 hover:bg-teal-700 text-white font-bold py-3 rounded-xl disabled:bg-slate-400"
              >
                <CheckCircle2 className="w-4 h-4" /> অনুমোদন দিন
              </button>
              <button
                onClick={() => decideQuote(activeQuote.id, 'reject')}
                disabled={busy !== null}
                className="flex-1 border border-slate-300 text-slate-700 font-bold py-3 rounded-xl hover:bg-slate-50 disabled:opacity-50"
              >
                বাতিল করুন
              </button>
            </div>
          )}
        </div>
      )}

      {['in_progress', 'awaiting_payment'].includes(req.status) && activeQuote?.status === 'approved' && (
        <div className="bg-white rounded-3xl p-6 sm:p-8 border border-slate-200 shadow-sm space-y-4">
          <h3 className="text-lg font-extrabold text-slate-900 flex items-center gap-2">
            <CreditCard className="w-5 h-5 text-teal-600" /> পেমেন্ট করুন ({money(activeQuote.total_amount)})
          </h3>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            {(['BKASH', 'NAGAD', 'SSLCOMMERZ'] as const).map((p) => (
              <button
                key={p}
                onClick={() => pay(p)}
                disabled={busy !== null}
                className="flex items-center justify-center gap-2 border border-slate-200 hover:border-teal-500 rounded-xl py-3 text-sm font-bold disabled:opacity-50"
              >
                {busy === `pay-${p}` && <Loader2 className="w-4 h-4 animate-spin" />}
                {{ BKASH: 'বিকাশ', NAGAD: 'নগদ', SSLCOMMERZ: 'কার্ড / অন্যান্য' }[p]}
              </button>
            ))}
          </div>
          <p className="text-xs text-slate-500 flex items-center gap-1.5">
            <ShieldCheck className="w-4 h-4 text-emerald-600" /> পেমেন্ট গেটওয়ে থেকে নিশ্চিত হওয়ার পরই কাজ সম্পন্ন দেখানো হবে।
          </p>
        </div>
      )}

      {actionError && (
        <p className="text-sm font-semibold text-red-700 bg-red-50 border border-red-200 rounded-xl px-4 py-3">{actionError}</p>
      )}

      {req.status_events.length > 0 && (
        <div className="bg-white rounded-3xl p-6 border border-slate-200 shadow-sm">
          <h3 className="text-sm font-extrabold text-slate-900 mb-3">টাইমলাইন</h3>
          <ol className="space-y-2">
            {[...req.status_events].reverse().map((e) => (
              <li key={e.id} className="text-xs flex justify-between gap-3">
                <span className="text-slate-700">{STATUS_LABELS[e.to_status] || e.to_status}</span>
                <span className="text-slate-400 shrink-0">{new Date(e.timestamp).toLocaleString('bn-BD')}</span>
              </li>
            ))}
          </ol>
        </div>
      )}
    </div>
  );
}
