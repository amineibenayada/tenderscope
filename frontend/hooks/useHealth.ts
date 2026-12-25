"use client";

import { useEffect, useState } from "react";

import { fetchHealth } from "@/lib/api";
import type { Health } from "@/lib/types";

/** undefined : vérification en cours. null : API injoignable. */
export function useHealth(intervalMs = 20_000): Health | null | undefined {
  const [health, setHealth] = useState<Health | null | undefined>(undefined);

  useEffect(() => {
    const controller = new AbortController();
    const check = () =>
      fetchHealth(controller.signal)
        .then(setHealth)
        .catch(() => {
          if (!controller.signal.aborted) setHealth(null);
        });
    void check();
    const timer = setInterval(check, intervalMs);
    return () => {
      controller.abort();
      clearInterval(timer);
    };
  }, [intervalMs]);

  return health;
}
