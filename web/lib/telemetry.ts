"use client";

import posthog from "posthog-js";
import { ulid } from "ulid";

const DISTINCT_ID_KEY = "callback_distinct_id";
let initialized = false;

export function getDistinctId(): string {
  if (typeof window === "undefined") return "";
  try {
    let id = window.sessionStorage.getItem(DISTINCT_ID_KEY);
    if (!id) {
      id = `anon_${ulid()}`;
      window.sessionStorage.setItem(DISTINCT_ID_KEY, id);
    }
    return id;
  } catch {
    return `anon_${ulid()}`;
  }
}

export function initTelemetry(): void {
  if (initialized || typeof window === "undefined") return;
  const key = process.env.NEXT_PUBLIC_POSTHOG_KEY;
  if (!key) return;
  try {
    posthog.init(key, {
      api_host: "/ingest",
      ui_host: "https://us.posthog.com",
      autocapture: false,
      capture_pageview: false,
      disable_session_recording: true,
      persistence: "memory",
    });
    const distinctId = getDistinctId();
    if (distinctId) {
      posthog.identify(distinctId);
    }
    initialized = true;
  } catch {
    // Non-blocking: telemetry never breaks UX
  }
}

export function trackEvent(event: string, properties?: Record<string, unknown>): void {
  if (typeof window === "undefined") return;
  if (!initialized) initTelemetry();
  if (!initialized) return;
  try {
    posthog.capture(event, properties);
  } catch {
    // Ignore telemetry failures
  }
}
