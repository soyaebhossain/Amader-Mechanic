'use client';

import Link from 'next/link';
import { LogOut, UserCircle2 } from 'lucide-react';
import { useAuth } from '@/lib/useAuth';

export default function NavAccount() {
  const { user, ready, logout } = useAuth();
  if (!ready) return null;
  if (!user) {
    return (
      <Link href="/login" className="flex items-center gap-1.5 text-sm font-semibold text-slate-600 hover:text-teal-600">
        <UserCircle2 className="w-4 h-4" />
        লগইন
      </Link>
    );
  }
  return (
    <div className="flex items-center gap-3">
      <Link href="/my-requests" className="flex items-center gap-1.5 text-sm font-semibold text-slate-700 hover:text-teal-600">
        <UserCircle2 className="w-4 h-4 text-teal-600" />
        <span className="hidden sm:inline">আমার রিকোয়েস্ট</span>
      </Link>
      <button onClick={logout} title="লগআউট" className="text-slate-400 hover:text-red-600">
        <LogOut className="w-4 h-4" />
      </button>
    </div>
  );
}
