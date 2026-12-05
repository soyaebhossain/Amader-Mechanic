'use client';

import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Clock, Loader2, MapPin, PhoneCall, Radio, Send, Star, UserCheck, XCircle } from 'lucide-react';
import {
  AdminServiceRequest,
  api,
  distanceKm,
  errorMessage,
  Provider,
  STATUS_LABELS,
  timeAgo,
  toBnDigits,
  URGENCY_LABELS,
} from '@/lib/api';

const ACTIVE = 'requested,matching,assigned,en_route,arrived,inspection,awaiting_quote_approval,in_progress,awaiting_payment';
const RADIUS_OPTIONS = [5, 15, 30, 100];

export default function DispatchConsolePage() {
  const [incidents, setIncidents] = useState<AdminServiceRequest[] | null>(null);
  const [providers, setProviders] = useState<Provider[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [radius, setRadius] = useState(15);
  const [busy, setBusy] = useState<string | null>(null);
  const [notice, setNotice] = useState<{ ok: boolean; text: string } | null>(null);

  const load = useCallback(async () => {
    try {
      const [reqs, provs] = await Promise.all([
        api<AdminServiceRequest[]>(`/service-requests/?status=${ACTIVE}`),
        api<Provider[]>('/providers/?verification_status=verified&is_online=1'),
      ]);
      setIncidents(reqs);
      setProviders(provs);
      setSelectedId((cur) => cur ?? reqs[0]?.id ?? null);
    } catch (e) {
      setNotice({ ok: false, text: errorMessage(e) });
    }
  }, []);

  useEffect(() => {
    load();
    const t = setInterval(load, 15000);
    return () => clearInterval(t);
  }, [load]);

  const selected = incidents?.find((i) => i.id === selectedId) || null;

  const nearby = useMemo(() => {
    if (!selected?.location) return [];
    return providers
      .filter((p) => p.latitude != null && p.longitude != null)
      .map((p) => ({ p, km: distanceKm(selected.location!, { latitude: p.latitude!, longitude: p.longitude! }) }))
      .filter((x) => x.km <= radius)
      .sort((a, b) => a.km - b.km);
  }, [selected, providers, radius]);

  const offer = async (providerId: string) => {
    if (!selected) return;
    setBusy(providerId);
    setNotice(null);
    try {
      await api('/dispatch/offers/manual/', {
        method: 'POST',
        json: { service_request: selected.id, provider: providerId, timeout_seconds: 180 },
      });
      setNotice({ ok: true, text: 'মেকানিককে অফার ও SMS পাঠানো হয়েছে। তিনি অ্যাপ থেকে গ্রহণ করলে এখানে দেখাবে।' });
    } catch (e) {
      setNotice({ ok: false, text: errorMessage(e) });
    } finally {
      setBusy(null);
    }
  };

  const cancel = async () => {
    if (!selected) return;
    setBusy('cancel');
    try {
      await api(`/service-requests/${selected.id}/transition/`, {
        method: 'POST',
        json: { status: 'cancelled', reason: 'ডিসপ্যাচার বাতিল করেছেন' },
      });
      setSelectedId(null);
      await load();
    } catch (e) {
      setNotice({ ok: false, text: errorMessage(e) });
    } finally {
      setBusy(null);
    }
  };

  const canOffer = selected && ['requested', 'matching'].includes(selected.status) && !selected.assigned_provider;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-slate-800">
        <div>
          <h1 className="text-2xl font-black text-white flex items-center gap-2">
            <span className="w-3 h-3 rounded-full bg-red-500 animate-pulse" /> লাইভ ডিসপ্যাচ ও ট্র্যাকিং কনসোল
          </h1>
          <p className="text-xs text-slate-400 mt-1">স্বয়ংক্রিয় ম্যাচিং কাউকে না পেলে এখান থেকে নির্দিষ্ট মেকানিককে কাজটি অফার করুন</p>
        </div>
        <label className="flex items-center gap-2 text-xs text-slate-400 bg-slate-900 border border-slate-800 rounded-xl px-3 py-2">
          রেডিয়াস:
          <select value={radius} onChange={(e) => setRadius(Number(e.target.value))} className="bg-transparent text-teal-300 font-bold focus:outline-none">
            {RADIUS_OPTIONS.map((r) => (
              <option key={r} value={r} className="bg-slate-900">{toBnDigits(r)} কিমি</option>
            ))}
          </select>
        </label>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-5 gap-6">
        <div className="xl:col-span-2 space-y-3">
          <div className="text-xs font-bold text-slate-400">সক্রিয় ইনসিডেন্ট ({toBnDigits(incidents?.length ?? 0)})</div>
          {!incidents && <Loader2 className="w-6 h-6 animate-spin text-teal-400" />}
          {incidents?.length === 0 && (
            <p className="text-sm text-slate-500 bg-slate-900 border border-slate-800 rounded-2xl p-8 text-center">এই মুহূর্তে কোনো সক্রিয় রিকোয়েস্ট নেই।</p>
          )}
          {incidents?.map((i) => (
            <button
              key={i.id}
              onClick={() => setSelectedId(i.id)}
              className={`w-full text-left rounded-2xl p-4 border transition ${
                i.id === selectedId ? 'bg-slate-900 border-teal-500/60' : 'bg-slate-900/60 border-slate-800 hover:border-slate-700'
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold text-teal-400">{i.id.slice(0, 8).toUpperCase()}</span>
                <span
                  className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${
                    i.urgency === 'CRITICAL_HIGHWAY' ? 'bg-red-500/20 text-red-300' : i.urgency === 'HIGH' ? 'bg-amber-500/20 text-amber-300' : 'bg-slate-800 text-slate-300'
                  }`}
                >
                  {URGENCY_LABELS[i.urgency] || i.urgency}
                </span>
              </div>
              <div className="text-sm font-bold text-white mt-2">{i.service_name || 'রোডসাইড সহায়তা'}</div>
              <div className="text-xs text-slate-400 flex items-center gap-1 mt-1"><MapPin className="w-3.5 h-3.5" />{i.pickup_address}</div>
              <div className="flex items-center justify-between mt-3 text-[11px]">
                <span className="text-slate-500 flex items-center gap-1"><Clock className="w-3.5 h-3.5" />{timeAgo(i.created_at)}</span>
                <span className={i.assigned_provider ? 'text-teal-300' : 'text-amber-300'}>{STATUS_LABELS[i.status] || i.status}</span>
              </div>
            </button>
          ))}
        </div>

        <div className="xl:col-span-3">
          {selected ? (
            <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 space-y-5">
              <div className="flex items-start justify-between gap-4">
                <div>
                  <span className="text-xs text-teal-400 font-bold">ইনসিডেন্ট: {selected.id.slice(0, 8).toUpperCase()}</span>
                  <h2 className="text-xl font-black text-white mt-1">{selected.service_name || 'রোডসাইড সহায়তা'}</h2>
                  {selected.vehicle_plate && <p className="text-xs text-slate-400">গাড়ি: {selected.vehicle_plate}</p>}
                </div>
                <a href={`tel:${selected.customer.phone_number}`} className="flex items-center gap-1.5 text-xs font-bold text-teal-300 border border-teal-500/30 rounded-xl px-3 py-2">
                  <PhoneCall className="w-4 h-4" /> কাস্টমারকে কল
                </a>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                <div className="bg-slate-950 rounded-xl p-3">
                  <div className="text-slate-500">কাস্টমার</div>
                  <div className="text-white font-bold mt-1">{selected.customer.full_name || '—'} ({selected.customer.phone_number})</div>
                </div>
                <div className="bg-slate-950 rounded-xl p-3">
                  <div className="text-slate-500">স্ট্যাটাস</div>
                  <div className="text-white font-bold mt-1">{STATUS_LABELS[selected.status] || selected.status}</div>
                </div>
              </div>
              <div className="bg-slate-950 rounded-xl p-4 text-xs space-y-2">
                <div className="text-slate-400 flex items-center gap-1"><MapPin className="w-4 h-4 text-red-400" />{selected.pickup_address}{selected.pickup_landmark ? ` (${selected.pickup_landmark})` : ''}</div>
                {selected.problem_description && <div className="text-amber-200 bg-amber-500/10 rounded-lg p-2">বিবরণ: {selected.problem_description}</div>}
                {selected.location && (
                  <a
                    className="text-teal-400 font-bold"
                    target="_blank"
                    rel="noreferrer"
                    href={`https://www.google.com/maps?q=${selected.location.latitude},${selected.location.longitude}`}
                  >
                    ম্যাপে দেখুন ↗
                  </a>
                )}
              </div>

              {selected.assigned_provider ? (
                <div className="bg-teal-500/10 border border-teal-500/20 rounded-xl p-4 flex items-center gap-3">
                  <UserCheck className="w-5 h-5 text-teal-300" />
                  <div className="text-sm text-white">
                    নিযুক্ত: <b>{selected.assigned_provider.user.full_name}</b> ({selected.assigned_provider.user.phone_number})
                  </div>
                </div>
              ) : (
                <div>
                  <div className="text-sm font-extrabold text-white mb-3">
                    {toBnDigits(radius)} কিমির মধ্যে অনলাইন মেকানিক ({toBnDigits(nearby.length)})
                  </div>
                  {nearby.length === 0 && <p className="text-xs text-slate-500">এই রেডিয়াসে কোনো ভেরিফায়েড অনলাইন মেকানিক নেই। রেডিয়াস বাড়িয়ে দেখুন।</p>}
                  <div className="space-y-2">
                    {nearby.map(({ p, km }) => (
                      <div key={p.id} className="bg-slate-950 border border-slate-800 rounded-xl p-3 flex items-center justify-between gap-3">
                        <div>
                          <div className="text-sm font-bold text-white flex items-center gap-2">
                            {p.user.full_name || p.user.phone_number}
                            <span className="text-[10px] text-amber-300 flex items-center gap-0.5"><Star className="w-3 h-3 fill-amber-400 text-amber-400" />{toBnDigits(Number(p.rating).toFixed(1))}</span>
                          </div>
                          <div className="text-[11px] text-slate-400">{toBnDigits(km.toFixed(1))} কিমি দূরে • {p.user.phone_number}</div>
                        </div>
                        <button
                          onClick={() => offer(p.id)}
                          disabled={!canOffer || busy !== null}
                          className="flex items-center gap-1.5 bg-teal-600 hover:bg-teal-500 text-white text-xs font-bold px-3 py-2 rounded-lg disabled:bg-slate-700"
                        >
                          {busy === p.id ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Send className="w-3.5 h-3.5" />}
                          অফার পাঠান
                        </button>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {notice && (
                <p className={`text-xs rounded-lg px-3 py-2 ${notice.ok ? 'text-emerald-300 bg-emerald-500/10' : 'text-red-300 bg-red-500/10'}`}>{notice.text}</p>
              )}

              <button onClick={cancel} disabled={busy !== null} className="text-xs font-bold text-red-300 flex items-center gap-1.5 disabled:opacity-50">
                <XCircle className="w-4 h-4" /> রিকোয়েস্ট বাতিল করুন
              </button>
            </div>
          ) : (
            <div className="bg-slate-900 border border-slate-800 rounded-2xl p-10 text-center text-slate-500 text-sm">
              <Radio className="w-8 h-8 mx-auto mb-3 text-slate-600" />
              বাম পাশ থেকে একটি ইনসিডেন্ট বেছে নিন
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
