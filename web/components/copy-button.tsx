"use client";

import { useEffect, useRef, useState } from "react";
import { AlertCircle, Check, Copy } from "lucide-react";

import { copyTextToClipboard, type CopyStatus } from "@/lib/clipboard";
import { cn } from "@/lib/utils";

export function CopyButton({
  value,
  label = "Copy to clipboard",
  className,
}: {
  value: string;
  label?: string;
  className?: string;
}) {
  const [status, setStatus] = useState<CopyStatus>("idle");
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    return () => {
      if (timerRef.current) clearTimeout(timerRef.current);
    };
  }, []);

  const feedbackLabel =
    status === "copied"
      ? "Copied"
      : status === "error"
        ? "Copy failed — select or download instead"
        : label;

  return (
    <button
      type="button"
      aria-label={feedbackLabel}
      title={feedbackLabel}
      data-copy-status={status}
      className={cn(
        "inline-flex shrink-0 items-center justify-center rounded-sm p-0.5 text-muted-foreground transition-colors hover:text-foreground",
        status === "error" && "text-destructive hover:text-destructive",
        className
      )}
      onClick={(event) => {
        event.preventDefault();
        event.stopPropagation();
        if (timerRef.current) clearTimeout(timerRef.current);
        void copyTextToClipboard(value).then((ok) => {
          setStatus(ok ? "copied" : "error");
          timerRef.current = setTimeout(() => setStatus("idle"), ok ? 1500 : 2500);
        });
      }}
    >
      {status === "copied" ? (
        <Check className="size-3" />
      ) : status === "error" ? (
        <AlertCircle className="size-3" />
      ) : (
        <Copy className="size-3" />
      )}
      <span className="sr-only" role="status">
        {status === "copied" ? "Copied" : status === "error" ? "Copy failed" : ""}
      </span>
    </button>
  );
}