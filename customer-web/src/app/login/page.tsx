'use client';

import { Suspense } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import PhoneLogin from '@/components/PhoneLogin';

function LoginInner() {
  const router = useRouter();
  const next = useSearchParams().get('next') || '/my-requests';
  return (
    <div className="max-w-4xl mx-auto px-4 py-16">
      <PhoneLogin onLoggedIn={() => router.push(next.startsWith('/') ? next : '/my-requests')} />
    </div>
  );
}

export default function LoginPage() {
  return (
    <Suspense>
      <LoginInner />
    </Suspense>
  );
}
