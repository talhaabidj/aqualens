"use client";

import { KeyRound } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useHydrated } from "@/hooks/use-hydrated";
import { getOperatorKey, setOperatorKey } from "@/lib/operator-key";

/** Lets the person who runs a deployment delete or edit shared water bodies from this browser. */
export function OperatorKeyCard() {
  const hydrated = useHydrated();
  // Saved in this browser: read from storage after hydration, then whatever the card last did.
  const [savedNow, setSaved] = useState<boolean | null>(null);
  const saved = savedNow ?? (hydrated && Boolean(getOperatorKey()));
  const [draft, setDraft] = useState("");

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <KeyRound className="size-4 text-aqua-500" aria-hidden />
          Operator key
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        <p className="text-sm text-muted-foreground">
          Anyone can assess and watch water bodies. On a public deployment, deleting or editing
          shared water bodies (including the drinking-water flag) needs the operator&rsquo;s key. It
          is stored only in this browser and sent only with changes.
        </p>
        {saved ? (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-border bg-surface-1 px-3 py-2">
            <span className="text-sm">A key is saved in this browser.</span>
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                setOperatorKey(null);
                setSaved(false);
                toast.success("Operator key removed from this browser");
              }}
            >
              Forget key
            </Button>
          </div>
        ) : (
          <form
            className="flex flex-wrap items-end gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              const key = draft.trim();
              if (!key) return;
              setOperatorKey(key);
              setDraft("");
              setSaved(true);
              toast.success("Operator key saved in this browser");
            }}
          >
            <div className="space-y-1.5 min-w-0 flex-1">
              <Label htmlFor="operator-key">Key</Label>
              <Input
                id="operator-key"
                type="password"
                autoComplete="off"
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                placeholder="Paste the operator key"
              />
            </div>
            <Button type="submit" disabled={!draft.trim()}>
              Save key
            </Button>
          </form>
        )}
      </CardContent>
    </Card>
  );
}
