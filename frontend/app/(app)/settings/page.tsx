"use client";

import { useTheme } from "next-themes";

import { FadeIn } from "@/components/motion/fade-in";
import { OperatorKeyCard } from "@/components/settings/operator-key-card";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Slider } from "@/components/ui/slider";
import { useMounted } from "@/hooks/use-mounted";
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
        <header>
          <h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">Settings</h1>
          <p className="mt-1 text-muted-foreground">Saved in this browser only.</p>
        </header>
      </FadeIn>

      <div className="space-y-4 mt-8">
        <FadeIn>
          <Card>
            <CardHeader>
              <CardTitle>Appearance</CardTitle>
            </CardHeader>
            <CardContent className="space-y-2">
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
            </CardContent>
          </Card>
        </FadeIn>

        <FadeIn>
          <Card>
            <CardHeader>
              <CardTitle>New assessments start with</CardTitle>
            </CardHeader>
            <CardContent className="space-y-6">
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
            </CardContent>
          </Card>
        </FadeIn>

        <FadeIn>
          <OperatorKeyCard />
        </FadeIn>
      </div>
    </div>
  );
}
