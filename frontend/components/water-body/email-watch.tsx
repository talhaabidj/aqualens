"use client";

import { useQuery } from "@tanstack/react-query";
import { Mail, MailCheck } from "lucide-react";
import { type FormEvent, useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { api } from "@/lib/api-client";
import type { UUID } from "@/lib/api-types";
import { queryKeys } from "@/lib/query-keys";

/**
 * Email alerts for a water body, for people who cannot use browser notifications (a utility's
 * locked-down desktop, a shared inbox). Double opt-in: one confirmation email, nothing else until
 * its link is followed; every alert has a one-click link to stop. Shown only when the server
 * has email configured.
 */
export function EmailWatch({ waterBodyId }: { waterBodyId: UUID }) {
  const id = useId();
  const config = useQuery({
    queryKey: queryKeys.watchConfig,
    queryFn: api.getWatchConfig,
    staleTime: Infinity,
  });
  const [email, setEmail] = useState("");
  const [status, setStatus] = useState<"idle" | "sending" | "sent">("idle");
  const [error, setError] = useState<string | null>(null);

  if (!config.data?.email_enabled) return null;

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!email.trim()) return;
    setStatus("sending");
    setError(null);
    try {
      await api.watchByEmail(waterBodyId, email.trim());
      setStatus("sent");
    } catch (err) {
      setStatus("idle");
      setError(err instanceof Error ? err.message : "Could not sign up");
    }
  }

  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button variant="outline" size="sm">
          <Mail className="size-3.5" /> Email alerts
        </Button>
      </PopoverTrigger>
      <PopoverContent className="w-80">
        {status === "sent" ? (
          <div className="space-y-1 text-sm" role="status">
            <p className="inline-flex items-center gap-1.5 font-medium">
              <MailCheck className="size-4 text-aqua-500" aria-hidden /> Check your inbox
            </p>
            <p className="text-muted-foreground">
              Follow the link in the email to start the alerts. Nothing else is sent until you do.
            </p>
          </div>
        ) : (
          <form onSubmit={submit} className="space-y-2">
            <Label htmlFor={`${id}-email`}>Email me when the risk level changes</Label>
            <Input
              id={`${id}-email`}
              type="email"
              autoComplete="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@utility.org"
            />
            {error ? (
              <p className="text-xs text-destructive" role="alert">
                {error}
              </p>
            ) : null}
            <Button type="submit" size="sm" disabled={status === "sending"} className="w-full">
              {status === "sending" ? "Sending…" : "Send confirmation email"}
            </Button>
            <p className="text-2xs text-muted-foreground">
              We store this address only to send these alerts. Every email has a link to stop.
            </p>
          </form>
        )}
      </PopoverContent>
    </Popover>
  );
}
