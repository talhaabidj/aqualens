"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Copy } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { SectionCard } from "@/components/app/section-card";
import { GlyphOpenData } from "@/components/art/glyphs";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useHydrated } from "@/hooks/use-hydrated";
import { api } from "@/lib/api-client";
import type { ApiKey, ApiKeyIssued } from "@/lib/api-types";
import { actionError } from "@/lib/errors";
import { formatDate } from "@/lib/format";
import { getOperatorKey } from "@/lib/operator-key";

const KEYS = ["api-keys"] as const;

/**
 * Organisation API keys (operator only): an organisation gets its own hourly quota instead of the
 * anonymous limits, and sends the key as ``X-API-Key``. A new key is shown once; AquaLens keeps
 * only its hash.
 */
export function ApiKeysCard() {
  const hydrated = useHydrated();
  const operatorKey = hydrated ? getOperatorKey() : null;
  return (
    <SectionCard
      id="api-keys-heading"
      glyph={GlyphOpenData}
      title="Organisation API keys"
      lead="A key lifts the anonymous rate limits for one organisation's scripts and dashboards."
    >
      {operatorKey ? (
        <KeysManager operatorKey={operatorKey} />
      ) : (
        <p className="text-sm text-muted-foreground">
          Save the operator key above to issue and revoke keys. Organisations send their key as the{" "}
          <code className="font-mono text-xs">X-API-Key</code> header.
        </p>
      )}
    </SectionCard>
  );
}

function KeysManager({ operatorKey }: { operatorKey: string }) {
  const client = useQueryClient();
  const keys = useQuery({
    queryKey: KEYS,
    queryFn: () => api.listApiKeys(operatorKey),
    retry: false,
  });
  const [organisation, setOrganisation] = useState("");
  const [perHour, setPerHour] = useState("60");
  const [issued, setIssued] = useState<ApiKeyIssued | null>(null);

  const issue = useMutation({
    mutationFn: () => api.issueApiKey(organisation.trim(), Number(perHour) || 60),
    onSuccess: (key) => {
      setIssued(key);
      setOrganisation("");
      void client.invalidateQueries({ queryKey: KEYS });
    },
    onError: (error) =>
      toast.error("Could not issue the key", { description: actionError(error, "Try again.") }),
  });
  const revoke = useMutation({
    mutationFn: (id: string) => api.revokeApiKey(id),
    onSuccess: (key) => {
      toast.success(`Key for ${key.organisation} revoked`);
      void client.invalidateQueries({ queryKey: KEYS });
    },
    onError: (error) =>
      toast.error("Could not revoke the key", { description: actionError(error, "Try again.") }),
  });

  return (
    <div className="space-y-5">
      <form
        className="flex flex-wrap items-end gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          if (organisation.trim().length >= 2) issue.mutate();
        }}
      >
        <div className="space-y-1.5 min-w-0 flex-1">
          <Label htmlFor="api-key-org">Organisation</Label>
          <Input
            id="api-key-org"
            value={organisation}
            onChange={(e) => setOrganisation(e.target.value)}
            placeholder="Lake Victoria Basin Commission"
            maxLength={120}
          />
        </div>
        <div className="space-y-1.5 w-36">
          <Label htmlFor="api-key-quota">Assessments an hour</Label>
          <Input
            id="api-key-quota"
            inputMode="numeric"
            value={perHour}
            onChange={(e) => setPerHour(e.target.value.replace(/\D/g, ""))}
          />
        </div>
        <Button type="submit" disabled={organisation.trim().length < 2 || issue.isPending}>
          Issue key
        </Button>
      </form>

      {issued ? <IssuedKey issued={issued} onDone={() => setIssued(null)} /> : null}

      {keys.isPending ? (
        <p className="text-sm text-muted-foreground">Loading keys…</p>
      ) : keys.isError ? (
        <p className="text-sm text-muted-foreground">
          The keys could not be read. Check that the operator key is the one this deployment uses.
        </p>
      ) : keys.data.length === 0 ? (
        <p className="text-sm text-muted-foreground">No organisation has a key yet.</p>
      ) : (
        <ul
          className="divide-y divide-border rounded-xl border border-border"
          aria-label="Issued keys"
        >
          {keys.data.map((key) => (
            <KeyRow
              key={key.id}
              apiKey={key}
              onRevoke={() => revoke.mutate(key.id)}
              busy={revoke.isPending}
            />
          ))}
        </ul>
      )}
    </div>
  );
}

function KeyRow({
  apiKey,
  onRevoke,
  busy,
}: {
  apiKey: ApiKey;
  onRevoke: () => void;
  busy: boolean;
}) {
  const revoked = Boolean(apiKey.revoked_at);
  return (
    <li className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
      <div className="min-w-0">
        <p className="font-medium">{apiKey.organisation}</p>
        <p className="text-xs text-muted-foreground">
          <code className="font-mono">{apiKey.key_prefix}…</code> · {apiKey.assessments_per_hour} an
          hour · issued {formatDate(apiKey.created_at)} ·{" "}
          {apiKey.last_used_at ? `last used ${formatDate(apiKey.last_used_at)}` : "not used yet"}
          {revoked ? ` · revoked ${formatDate(apiKey.revoked_at!)}` : ""}
        </p>
      </div>
      {revoked ? (
        <span className="text-xs text-muted-foreground">Revoked</span>
      ) : (
        <Button
          variant="outline"
          size="sm"
          onClick={onRevoke}
          disabled={busy}
          aria-label={`Revoke the key of ${apiKey.organisation}`}
        >
          Revoke
        </Button>
      )}
    </li>
  );
}

function IssuedKey({ issued, onDone }: { issued: ApiKeyIssued; onDone: () => void }) {
  const [copied, setCopied] = useState(false);
  return (
    <div role="status" className="rounded-xl border border-primary/40 bg-primary/5 p-4">
      <p className="text-sm font-medium">Key for {issued.organisation}: copy it now</p>
      <p className="text-xs text-muted-foreground">
        It is shown only once; AquaLens keeps a hash of it, not the key.
      </p>
      <div className="mt-2 flex items-center gap-2">
        <code className="min-w-0 flex-1 truncate rounded-md bg-card px-2 py-1.5 font-mono text-xs">
          {issued.key}
        </code>
        <Button
          variant="outline"
          size="sm"
          onClick={() => {
            void navigator.clipboard?.writeText(issued.key).then(() => setCopied(true));
          }}
        >
          {copied ? (
            <Check className="size-3.5" aria-hidden />
          ) : (
            <Copy className="size-3.5" aria-hidden />
          )}
          {copied ? "Copied" : "Copy"}
        </Button>
        <Button variant="ghost" size="sm" onClick={onDone}>
          Done
        </Button>
      </div>
    </div>
  );
}
