"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";

import { TZ_COOKIE, TZ_NAME_COOKIE } from "@/lib/activity";

/**
 * Hours are bucketed on the viewer's local clock, which only the browser knows.
 * Stores its UTC offset and IANA zone name (e.g. "America/New_York") in cookies
 * the server pages read, and refreshes once if either changed. The zone name is
 * what lets the server handle daylight-saving days correctly.
 */
export function TimezoneSync({
  current,
  currentTz,
}: {
  current: number;
  currentTz: string | null;
}) {
  const router = useRouter();

  useEffect(() => {
    const offset = -new Date().getTimezoneOffset();
    const tz = Intl.DateTimeFormat().resolvedOptions().timeZone;
    if (offset === current && tz === currentTz) return;
    document.cookie = `${TZ_COOKIE}=${offset}; path=/; max-age=31536000; samesite=lax`;
    if (tz) {
      document.cookie = `${TZ_NAME_COOKIE}=${tz}; path=/; max-age=31536000; samesite=lax`;
    }
    router.refresh();
  }, [current, currentTz, router]);

  return null;
}