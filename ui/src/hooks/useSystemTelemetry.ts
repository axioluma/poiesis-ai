import { useState, useEffect, useCallback, useRef } from "react";
import { SystemTelemetryData } from "../types";

const API_BASE = "http://127.0.0.1:8000";

export function useSystemTelemetry(pollingIntervalMs: number = 4500) {
  const [telemetry, setTelemetry] = useState<SystemTelemetryData | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const isMountedRef = useRef<boolean>(true);

  const fetchTelemetry = useCallback(async () => {
    if (typeof document !== "undefined" && document.hidden) {
      return;
    }
    try {
      const res = await fetch(`${API_BASE}/system/telemetry`);
      if (!res.ok) {
        throw new Error(`HTTP ${res.status}`);
      }
      const data: SystemTelemetryData = await res.json();
      if (isMountedRef.current) {
        setTelemetry(data);
        setError(null);
        setIsLoading(false);
      }
    } catch (err: any) {
      if (isMountedRef.current) {
        setError(err.message || "Failed to fetch telemetry");
        setIsLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    isMountedRef.current = true;
    fetchTelemetry();

    const intervalId = setInterval(() => {
      fetchTelemetry();
    }, pollingIntervalMs);

    const handleVisibilityChange = () => {
      if (typeof document !== "undefined" && !document.hidden) {
        fetchTelemetry();
      }
    };
    document.addEventListener("visibilitychange", handleVisibilityChange);

    return () => {
      isMountedRef.current = false;
      clearInterval(intervalId);
      document.removeEventListener("visibilitychange", handleVisibilityChange);
    };
  }, [fetchTelemetry, pollingIntervalMs]);

  return {
    telemetry,
    isLoading,
    error,
    refresh: fetchTelemetry,
  };
}
