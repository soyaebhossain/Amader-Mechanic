'use client';

import { useEffect, useState } from 'react';
import { api, Overview } from './api';

/** Dashboard counters, refreshed every 20 seconds. */
export function useOverview() {
  const [data, setData] = useState<Overview | null>(null);
  useEffect(() => {
    let alive = true;
    const load = () => api<Overview>('/backoffice/overview/').then((d) => alive && setData(d)).catch(() => {});
    load();
    const t = setInterval(load, 20000);
    return () => {
      alive = false;
      clearInterval(t);
    };
  }, []);
  return data;
}
