import { useEffect, useState } from 'react';
import { ApiError } from '../../../shared/api/client';

type Loader<T> = (signal: AbortSignal) => Promise<T>;

export function marketError(error: unknown) {
  if (error instanceof ApiError) {
    if (error.status === 409 || error.status === 404) {
      return 'The invoice, revision or release is no longer available. Refresh to reload the current records.';
    }
    return error.message;
  }
  return 'Could not reach the market service. Refresh and try again.';
}

// Tie the displayed response to the active request even before the old effect cleans up.
export function useMarketData<T>(load: Loader<T> | null, onSessionExpired: () => void) {
  const [result, setResult] = useState<{ load: Loader<T>; data?: T; error?: string }>();
  useEffect(() => {
    if (!load) return;
    const controller = new AbortController();
    const { signal } = controller;
    load(signal).then(data => {
      if (!signal.aborted) setResult({ load, data });
    }).catch(error => {
      if (signal.aborted) return;
      if (error instanceof ApiError && error.status === 401) return onSessionExpired();
      setResult({ load, error: marketError(error) });
    });
    return () => controller.abort();
  }, [load, onSessionExpired]);
  return result && result.load === load ? result : { data: undefined, error: undefined };
}
