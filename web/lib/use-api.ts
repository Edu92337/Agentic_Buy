"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, errorMessage } from "@/lib/api";

export type Resource<T> = {
  data: T | null;
  error: string | null;
  status: number | null;
  loading: boolean;
  reload: () => void;
  setData: (fn: (prev: T | null) => T | null) => void;
};

/** Busca dados da API com estados de loading/erro e cancelamento ao desmontar. */
export function useApi<T>(fetcher: (signal: AbortSignal) => Promise<T>): Resource<T> {
  const [data, setDataState] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [tick, setTick] = useState(0);
  const fetcherRef = useRef(fetcher);
  useEffect(() => {
    fetcherRef.current = fetcher;
  });

  useEffect(() => {
    const ac = new AbortController();
    fetcherRef
      .current(ac.signal)
      .then((d) => {
        if (ac.signal.aborted) return;
        setDataState(d);
        setError(null);
        setStatus(null);
      })
      .catch((e: unknown) => {
        if (ac.signal.aborted) return;
        setError(errorMessage(e));
        setStatus(e instanceof ApiError ? e.status : null);
      })
      .finally(() => {
        if (!ac.signal.aborted) setLoading(false);
      });
    return () => ac.abort();
  }, [tick]);

  const reload = useCallback(() => {
    setLoading(true);
    setTick((t) => t + 1);
  }, []);
  const setData = useCallback((fn: (prev: T | null) => T | null) => setDataState(fn), []);

  return { data, error, status, loading, reload, setData };
}
