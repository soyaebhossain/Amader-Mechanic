'use client';

import { useEffect, useState } from 'react';
import { ApiUser, auth } from './api';

/** Current logged-in user (null when logged out); re-renders on login/logout. */
export function useAuth() {
  const [user, setUser] = useState<ApiUser | null>(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    const sync = () => {
      setUser(auth.getAccess() ? auth.getUser() : null);
      setReady(true);
    };
    sync();
    window.addEventListener('am-auth-changed', sync);
    window.addEventListener('storage', sync);
    return () => {
      window.removeEventListener('am-auth-changed', sync);
      window.removeEventListener('storage', sync);
    };
  }, []);

  return { user, ready, logout: auth.clear };
}
