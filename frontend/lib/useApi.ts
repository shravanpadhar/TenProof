"use client";
import { useCallback, useEffect, useState } from "react";
import { ApiError, get } from "./api";
import type { ApiErrorBody } from "./types";

/** Loads one GET route. `data` and `error` are both null while it loads. */
export function useApi<T>(path: string) {
  const [state, setState] = useState<{ data: T | null; error: ApiErrorBody | null }>({ data: null, error: null });
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let active = true;
    get<T>(path).then(
      (data) => active && setState({ data, error: null }),
      (e) => active && setState({ data: null, error: e instanceof ApiError ? e.body : { code: "SERVER_ERROR", message: "Something went wrong." } }),
    );
    return () => {
      active = false;
    };
  }, [path, attempt]);
  const retry = useCallback(() => {
    setState({ data: null, error: null });
    setAttempt((n) => n + 1);
  }, []);
  return { ...state, retry };
}
