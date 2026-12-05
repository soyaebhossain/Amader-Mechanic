'use client';

import React from 'react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { BadgeCheck, Building2, CreditCard, LayoutDashboard, LogOut, Radio, Wrench } from 'lucide-react';
import { toBnDigits } from '@/lib/api';
import { useAuth } from '@/lib/useAuth';
import { useOverview } from '@/lib/useOverview';

export const Sidebar = () => {
  const pathname = usePathname();
  const overview = useOverview();
  const { user, logout } = useAuth();

  const links = [
    { href: '/', label: 'ওভারভিউ ড্যাশবোর্ড', icon: LayoutDashboard, iconCls: '' },
    {
      href: '/dispatch',
      label: 'লাইভ ডিসপ্যাচ সেন্টার',
      icon: Radio,
      iconCls: 'text-amber-400',
      badge: overview ? `${toBnDigits(overview.active_requests)} লাইভ` : null,
      badgeCls: 'bg-amber-500/20 text-amber-300',
    },
    {
      href: '/verifications',
      label: 'মেকানিক ভেরিফিকেশন (KYC)',
      icon: BadgeCheck,
      iconCls: 'text-emerald-400',
      badge: overview ? `${toBnDigits(overview.pending_kyc)} পেন্ডিং` : null,
      badgeCls: 'bg-emerald-500/20 text-emerald-300',
    },
    { href: '/ledger', label: 'ফাইন্যান্স ও লেজার', icon: CreditCard, iconCls: 'text-teal-400' },
    { href: '/fleet', label: 'পার্টনার গ্যারেজ ও ফ্লিট', icon: Building2, iconCls: 'text-blue-400' },
  ];

  return (
    <aside className="w-64 bg-slate-900 border-r border-slate-800 flex flex-col shrink-0 min-h-screen">
      <div className="h-16 px-6 flex items-center gap-3 border-b border-slate-800">
        <div className="w-9 h-9 rounded-xl bg-teal-500/10 border border-teal-500/20 text-teal-400 flex items-center justify-center font-bold">
          <Wrench className="w-5 h-5" />
        </div>
        <div>
          <span className="text-sm font-extrabold text-white block tracking-tight">আমাদের মেকানিক</span>
          <span className="text-[10px] text-teal-400 font-bold uppercase tracking-wider block">Admin & Dispatch</span>
        </div>
      </div>

      <nav className="flex-1 px-4 py-6 space-y-1 text-sm font-semibold">
        {links.map(({ href, label, icon: Icon, iconCls, badge, badgeCls }) => {
          const active = href === '/' ? pathname === '/' : pathname.startsWith(href);
          return (
            <Link
              key={href}
              href={href}
              className={`flex items-center gap-3 px-3.5 py-2.5 rounded-xl transition ${
                active
                  ? 'bg-teal-600/10 text-teal-400 border border-teal-500/20'
                  : 'text-slate-400 hover:text-white hover:bg-slate-800'
              }`}
            >
              <Icon className={`w-4 h-4 ${iconCls}`} />
              <span>{label}</span>
              {badge && <span className={`ml-auto text-[10px] px-2 py-0.5 rounded-full font-bold ${badgeCls}`}>{badge}</span>}
            </Link>
          );
        })}
      </nav>

      <div className="p-4 border-t border-slate-800/80">
        <div className="bg-slate-800/60 rounded-xl p-3 border border-slate-700/50 flex items-center gap-3">
          <div className="w-8 h-8 rounded-full bg-teal-500/20 border border-teal-500/30 flex items-center justify-center text-teal-400 text-xs font-bold">
            {(user?.full_name || 'AD').slice(0, 2)}
          </div>
          <div className="flex-1 overflow-hidden">
            <span className="text-xs font-bold text-white block truncate">{user?.full_name || user?.phone_number}</span>
            <span className="text-[10px] text-emerald-400 font-semibold flex items-center gap-1">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" /> অন-ডিউটি
            </span>
          </div>
          <button onClick={logout} title="লগআউট" className="text-slate-500 hover:text-red-400">
            <LogOut className="w-4 h-4" />
          </button>
        </div>
      </div>
    </aside>
  );
};
