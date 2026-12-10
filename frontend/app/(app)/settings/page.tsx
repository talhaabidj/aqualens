"use client";

import { useTheme } from "next-themes";

import { PageHeader } from "@/components/app/page-header";
import { SectionCard } from "@/components/app/section-card";
import { GlyphCalendar, GlyphTheme } from "@/components/art/glyphs";
import { FadeIn } from "@/components/motion/fade-in";
import { ApiKeysCard } from "@/components/settings/api-keys-card";
import { MyWatchesCard } from "@/components/settings/my-watches-card";
import { OperatorKeyCard } from "@/components/settings/operator-key-card";
import { Label } from "@/components/ui/label";
import { Slider } from "@/components/ui/slider";
import { useMounted } from "@/hooks/use-mounted";
import { getOperatorKey } from "@/lib/operator-key";
import { useStoredState } from "@/hooks/use-stored-state";
import { DEFAULT_PREFS, PREFS_KEY, parsePrefs } from "@/lib/preferences";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";

export default function SettingsPage() {
  const { theme, setTheme, themes } = useTheme();
  // The theme is read from this browser's storage, so the server renders the select empty (a
  // value here on the server and another in the browser was React error #418).
  const mounted = useMounted();
  const [prefs, setPrefs] = useStoredState(PREFS_KEY, DEFAULT_PREFS, parsePrefs);

  return (
    <div className="container max-w-3xl py-10">
      <FadeIn>
        <PageHeader title="Settings" lead="Saved in this browser only." />
      </FadeIn>

      <div className="space-y-4 mt-8">
        <FadeIn>
          <SectionCard id="appearance-heading" glyph={GlyphTheme} title="Appearance">
            <div className="space-y-2">
              <Label htmlFor="theme">Theme</Label>
              <Select value={mounted ? theme : undefined} onValueChange={(v) => setTheme(v)}>
                <SelectTrigger id="theme" className="max-w-xs capitalize">
                  <SelectValue placeholder="Theme" />
                </SelectTrigger>
                <SelectContent>
                  {themes.map((t) => (
                    <SelectItem key={t} value={t} className="capitalize">
                      {t}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </SectionCard>
        </FadeIn>

        <FadeIn>
          <SectionCard
            id="defaults-heading"
            glyph={GlyphCalendar}
            title="New assessments start with"
          >
            <div className="space-y-6">
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <Label id="lookback-label">Images from the last</Label>
                  <span className="text-sm font-medium tabular-nums">
                    {prefs.defaultLookbackDays} days
                  </span>
                </div>
                <Slider
                  min={1}
                  max={120}
                  value={[prefs.defaultLookbackDays]}
                  onValueChange={(v) =>
                    setPrefs((p) => ({ ...p, defaultLookbackDays: v[0] ?? p.defaultLookbackDays }))
                  }
                  aria-labelledby="lookback-label"
                />
              </div>
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <Label id="cloud-label">Most cloud allowed</Label>
                  <span className="text-sm font-medium tabular-nums">{prefs.defaultCloud} %</span>
                </div>
                <Slider
                  min={0}
                  max={80}
                  value={[prefs.defaultCloud]}
                  onValueChange={(v) =>
                    setPrefs((p) => ({ ...p, defaultCloud: v[0] ?? p.defaultCloud }))
                  }
                  aria-labelledby="cloud-label"
                />
              </div>
            </div>
          </SectionCard>
        </FadeIn>

        <FadeIn>
          <MyWatchesCard />
        </FadeIn>

        {/* Operator tools are not for visitors (QA doc 28): folded, open for someone who has a key. */}
        <FadeIn>
          <details
            className="group rounded-2xl border border-border bg-card"
            open={mounted && Boolean(getOperatorKey())}
          >
            <summary className="cursor-pointer list-none px-5 py-4 marker:hidden sm:px-6">
              <span className="font-semibold tracking-tight">For operators and organisations</span>
              <span className="mt-0.5 block text-sm text-muted-foreground">
                Keys for managing shared water bodies and for organisations&apos; scripts. Visitors
                do not need these.
              </span>
            </summary>
            <div className="space-y-6 border-t border-border p-3 sm:p-4">
              <OperatorKeyCard />
              <ApiKeysCard />
            </div>
          </details>
        </FadeIn>
      </div>
    </div>
  );
}
