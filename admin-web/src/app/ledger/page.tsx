'use client';

import React, { useEffect, useMemo, useState } from 'react';
import { ArrowDownLeft, ArrowUpRight, CreditCard, Download, Loader2 } from 'lucide-react';
import { api, errorMessage, money, toBnDigits } from '@/lib/api';

interface LedgerEntry {
  id: string;
  entry_type: 'PLATFORM_REVENUE' | 'PROVIDER_PAYABLE' | 'GATEWAY_FEE' | 'CUSTOMER_REFUND';
  balance_type: 'DEBIT' | 'CREDIT';
  amount: string;
  currency: string;
  notes: string;
  created_at: string;
  service_request_id: string;
  payment_provider: string;
  transaction_id: string | null;
}

const TYPE_LABELS: Record<string, string> = {
  PLATFORM_REVENUE: 'প্ল্যাটফর্ম কমিশন',
  PROVIDER_PAYABLE: 'মেকানিকের পাওনা',
  GATEWAY_FEE: 'গেটওয়ে ফি',
  CUSTOMER_REFUND: 'রিফান্ড',
};

export default function LedgerManagementPage() {
  const [entries, setEntries] = useState<LedgerEntry[] | null>(null);
  const [filter, setFilter] = useState('ALL');
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<LedgerEntry[]>('/backoffice/ledger/').then(setEntries).catch((e) => setError(errorMessage(e)));
  }, []);

  const shown = useMemo(() => (entries || []).filter((e) => filter === 'ALL' || e.entry_type === filter), [entries, filter]);
  const totals = useMemo(() => {
    const sum = (type: string) =>
      (entries || []).filter((e) => e.entry_type === type).reduce((s, e) => s + (e.balance_type === 'CREDIT' ? 1 : -1) * Number(e.amount), 0);
    return { revenue: sum('PLATFORM_REVENUE'), payable: sum('PROVIDER_PAYABLE') };
  }, [entries]);

  const exportCsv = () => {
    const rows = [
      ['created_at', 'entry_type', 'balance_type', 'amount', 'currency', 'payment_provider', 'transaction_id', 'service_request_id', 'notes'],
      ...shown.map((e) => [e.created_at, e.entry_type, e.balance_type, e.amount, e.currency, e.payment_provider, e.transaction_id || '', e.service_request_id, e.notes]),
    ];
    const csv = rows.map((r) => r.map((c) => `"${String(c).replace(/"/g, '""')}"`).join(',')).join('\n');
    const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }));
    const a = document.createElement('a');
    a.href = url;
    a.download = 'ledger.csv';
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-black text-white flex items-center gap-2">
            <CreditCard className="w-6 h-6 text-teal-400" /> ফাইন্যান্স ও লেজার
          </h1>
          <p className="text-xs text-slate-400 mt-1">সফল পেমেন্ট থেকে তৈরি ডাবল-এন্ট্রি লেজার (সর্বশেষ ২০০টি এন্ট্রি)। মেকানিক পে-আউট প্রতি মাসের ১ তারিখে স্বয়ংক্রিয়ভাবে হয়।</p>
        </div>
        <button onClick={exportCsv} disabled={!shown.length} className="flex items-center gap-2 border border-slate-700 text-slate-200 text-xs font-bold px-4 py-2.5 rounded-xl hover:bg-slate-900 disabled:opacity-40">
          <Download className="w-4 h-4" /> CSV ডাউনলোড
        </button>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5">
          <div className="text-xs text-slate-400">প্ল্যাটফর্ম কমিশন (তালিকায়)</div>
          <div className="text-2xl font-black text-white mt-2">{money(totals.revenue)}</div>
        </div>
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5">
          <div className="text-xs text-slate-400">মেকানিকদের নিট পাওনা (তালিকায়)</div>
          <div className="text-2xl font-black text-white mt-2">{money(totals.payable)}</div>
        </div>
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5">
          <div className="text-xs text-slate-400">মোট এন্ট্রি</div>
          <div className="text-2xl font-black text-white mt-2">{toBnDigits(entries?.length ?? 0)}</div>
        </div>
      </div>

      <div className="flex gap-2 flex-wrap">
        {['ALL', ...Object.keys(TYPE_LABELS)].map((t) => (
          <button
            key={t}
            onClick={() => setFilter(t)}
            className={`px-3 py-1.5 rounded-lg text-xs font-bold border ${filter === t ? 'bg-teal-600/10 text-teal-300 border-teal-500/30' : 'text-slate-400 border-slate-800'}`}
          >
            {t === 'ALL' ? 'সব' : TYPE_LABELS[t]}
          </button>
        ))}
      </div>

      {error && <p className="text-xs text-red-300 bg-red-500/10 rounded-lg px-3 py-2">{error}</p>}

      <div className="bg-slate-900 border border-slate-800 rounded-2xl overflow-x-auto">
        <table className="w-full text-xs">
          <thead className="text-left text-slate-500">
            <tr className="border-b border-slate-800">
              <th className="px-5 py-3 font-semibold">তারিখ</th>
              <th className="px-5 py-3 font-semibold">ধরন</th>
              <th className="px-5 py-3 font-semibold">গেটওয়ে / TrxID</th>
              <th className="px-5 py-3 font-semibold">রিকোয়েস্ট</th>
              <th className="px-5 py-3 font-semibold text-right">পরিমাণ</th>
            </tr>
          </thead>
          <tbody>
            {!entries && !error && (
              <tr><td colSpan={5} className="py-10"><Loader2 className="w-5 h-5 animate-spin text-teal-400 mx-auto" /></td></tr>
            )}
            {entries && shown.length === 0 && (
              <tr><td colSpan={5} className="px-5 py-10 text-center text-slate-500">এখনো কোনো লেজার এন্ট্রি নেই। প্রথম সফল পেমেন্টের পর এখানে দেখাবে।</td></tr>
            )}
            {shown.map((e) => (
              <tr key={e.id} className="border-b border-slate-800/60">
                <td className="px-5 py-3 text-slate-400">{new Date(e.created_at).toLocaleString('bn-BD')}</td>
                <td className="px-5 py-3 text-white font-semibold">{TYPE_LABELS[e.entry_type] || e.entry_type}</td>
                <td className="px-5 py-3 text-slate-300">{e.payment_provider} {e.transaction_id ? `• ${e.transaction_id}` : ''}</td>
                <td className="px-5 py-3 text-teal-400 font-bold">{e.service_request_id.slice(0, 8).toUpperCase()}</td>
                <td className={`px-5 py-3 text-right font-bold ${e.balance_type === 'CREDIT' ? 'text-emerald-300' : 'text-red-300'}`}>
                  <span className="inline-flex items-center gap-1">
                    {e.balance_type === 'CREDIT' ? <ArrowDownLeft className="w-3.5 h-3.5" /> : <ArrowUpRight className="w-3.5 h-3.5" />}
                    {money(e.amount)}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
