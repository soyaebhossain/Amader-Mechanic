'use client';

import React, { useEffect, useState } from 'react';
import Link from 'next/link';
import { ArrowRight, BadgeCheck, DollarSign, MapPin, Radio, TrendingUp } from 'lucide-react';
import { AdminServiceRequest, api, money, STATUS_LABELS, timeAgo, toBnDigits } from '@/lib/api';
import { useOverview } from '@/lib/useOverview';

export default function AdminDashboardPage() {
  const overview = useOverview();
  const [recent, setRecent] = useState<AdminServiceRequest[] | null>(null);

  useEffect(() => {
    const load = () => api<AdminServiceRequest[]>('/service-requests/').then((r) => setRecent(r.slice(0, 10))).catch(() => {});
    load();
    const t = setInterval(load, 20000);
    return () => clearInterval(t);
  }, []);

  const stats = [
    {
      title: 'সক্রিয় লাইভ ইনসিডেন্ট',
      value: overview ? `${toBnDigits(overview.active_requests)}টি` : '—',
      change: overview ? `শেষ ১ ঘণ্টায় ${toBnDigits(overview.new_requests_last_hour)}টি নতুন` : '',
      icon: Radio,
      color: 'text-amber-400 bg-amber-500/10 border-amber-500/20',
    },
    {
      title: 'আজকের গ্রস সার্ভিস মূল্য (GSV)',
      value: overview ? money(overview.gross_service_value_today) : '—',
      change: overview ? `আজ ${toBnDigits(overview.completed_today)}টি কাজ সম্পন্ন` : '',
      icon: DollarSign,
      color: 'text-emerald-400 bg-emerald-500/10 border-emerald-500/20',
    },
    {
      title: 'আজকের প্ল্যাটফর্ম কমিশন',
      value: overview ? money(overview.platform_revenue_today) : '—',
      change: 'লেজার থেকে',
      icon: TrendingUp,
      color: 'text-teal-400 bg-teal-500/10 border-teal-500/20',
    },
    {
      title: 'পেন্ডিং মেকানিক KYC',
      value: overview ? `${toBnDigits(overview.pending_kyc)} জন` : '—',
      change: overview ? `${toBnDigits(overview.online_providers)} জন মেকানিক এখন অনলাইনে` : '',
      icon: BadgeCheck,
      color: 'text-blue-400 bg-blue-500/10 border-blue-500/20',
    },
  ];

  return (
    <div className="space-y-8">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-black text-white">এক্সিকিউটিভ কন্ট্রোল প্যানেল</h1>
          <p className="text-xs text-slate-400 mt-1">সব চলমান রোডসাইড রিকোয়েস্ট ও মেকানিক নেটওয়ার্কের লাইভ চিত্র</p>
        </div>
        <Link href="/dispatch" className="flex items-center gap-2 bg-teal-600 hover:bg-teal-500 text-white text-sm font-bold px-4 py-2.5 rounded-xl">
          <Radio className="w-4 h-4" /> লাইভ ডিসপ্যাচ কনসোল খুলুন
        </Link>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4">
        {stats.map((s) => (
          <div key={s.title} className="bg-slate-900 border border-slate-800 rounded-2xl p-5">
            <div className="flex items-start justify-between">
              <span className="text-xs font-semibold text-slate-400">{s.title}</span>
              <span className={`w-9 h-9 rounded-xl border flex items-center justify-center ${s.color}`}>
                <s.icon className="w-4 h-4" />
              </span>
            </div>
            <div className="text-2xl font-black text-white mt-3">{s.value}</div>
            <div className="text-[11px] text-teal-400 font-semibold mt-1">{s.change}</div>
          </div>
        ))}
      </div>

      <div className="bg-slate-900 border border-slate-800 rounded-2xl overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-800 flex items-center justify-between">
          <div>
            <h2 className="text-sm font-extrabold text-white">সাম্প্রতিক রিকোয়েস্ট</h2>
            <p className="text-[11px] text-slate-500">সর্বশেষ ১০টি</p>
          </div>
          <Link href="/dispatch" className="text-xs font-bold text-teal-400 flex items-center gap-1">
            ডিসপ্যাচে দেখুন <ArrowRight className="w-3.5 h-3.5" />
          </Link>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="text-slate-500 text-left">
              <tr className="border-b border-slate-800">
                <th className="px-6 py-3 font-semibold">আইডি</th>
                <th className="px-6 py-3 font-semibold">সার্ভিস</th>
                <th className="px-6 py-3 font-semibold">ঘটনাস্থল</th>
                <th className="px-6 py-3 font-semibold">গ্রাহক</th>
                <th className="px-6 py-3 font-semibold">মেকানিক</th>
                <th className="px-6 py-3 font-semibold">স্ট্যাটাস</th>
              </tr>
            </thead>
            <tbody>
              {recent?.length === 0 && (
                <tr>
                  <td colSpan={6} className="px-6 py-10 text-center text-slate-500">এখনো কোনো রিকোয়েস্ট আসেনি।</td>
                </tr>
              )}
              {recent?.map((r) => (
                <tr key={r.id} className="border-b border-slate-800/60 hover:bg-slate-800/30">
                  <td className="px-6 py-4 font-bold text-teal-400">{r.id.slice(0, 8).toUpperCase()}</td>
                  <td className="px-6 py-4 text-white font-semibold">{r.service_name || '—'}</td>
                  <td className="px-6 py-4 text-slate-300">
                    <span className="flex items-center gap-1"><MapPin className="w-3.5 h-3.5 text-slate-500" />{r.pickup_address}</span>
                    <span className="text-[10px] text-slate-500">{timeAgo(r.created_at)}</span>
                  </td>
                  <td className="px-6 py-4 text-slate-300">{r.customer.full_name || r.customer.phone_number}</td>
                  <td className="px-6 py-4 text-slate-300">{r.assigned_provider?.user.full_name || 'অপেক্ষমাণ'}</td>
                  <td className="px-6 py-4">
                    <span className="px-2 py-1 rounded-full bg-teal-500/10 text-teal-300 border border-teal-500/20 text-[10px] font-bold">
                      {STATUS_LABELS[r.status] || r.status}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
