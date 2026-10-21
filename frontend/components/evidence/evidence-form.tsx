"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { Camera, Check, Loader2, LocateFixed } from "lucide-react";
import { useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { toast } from "sonner";
import { z } from "@/lib/zod";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { useSubmitEvidence } from "@/hooks/use-evidence";
import type { Odor, UUID, WaterColor } from "@/lib/api-types";
import { cn } from "@/lib/utils";

// The API's limits (backend/app/schemas/evidence.py), checked here first with plain messages.
const MAX_COUNT = 100_000;
const MAX_RAIN_24H_MM = 2_000;

const count = () =>
  z.coerce
    .number({ message: "Enter a whole number." })
    .int("Enter a whole number.")
    .min(0, "Enter 0 or more.")
    .max(MAX_COUNT, "At most 100,000.");

export const SCHEMA = z.object({
  water_color: z.enum(["clear", "blue", "green", "brown", "yellow", "red", "black", "other"]),
  odor: z.enum(["none", "earthy", "musty", "fishy", "rotten", "chemical", "sewage", "other"]),
  algae_present: z.boolean(),
  dead_fish_count: count(),
  rainfall_mm: z.coerce
    .number({ message: "Enter a number of millimetres." })
    .min(0, "Enter 0 or more.")
    .max(MAX_RAIN_24H_MM, "At most 2,000 mm in 24 hours."),
  complaints_count: count(),
  notes: z.string().max(2000, "At most 2,000 characters.").optional(),
  reporter_name: z.string().max(120, "At most 120 characters.").optional(),
});

// What the inputs hold (numbers arrive as text and are coerced) and what the schema returns.
type FormInput = z.input<typeof SCHEMA>;
type FormValues = z.output<typeof SCHEMA>;

const COLOR_OPTIONS: WaterColor[] = [
  "clear",
  "blue",
  "green",
  "brown",
  "yellow",
  "red",
  "black",
  "other",
];
const ODOR_OPTIONS: Odor[] = [
  "none",
  "earthy",
  "musty",
  "fishy",
  "rotten",
  "chemical",
  "sewage",
  "other",
];

const PHOTO_TYPES = ["image/jpeg", "image/png", "image/webp"];
const MAX_PHOTO_BYTES = 10 * 1024 * 1024;

/** Why a chosen file cannot be the photo (the API refuses it too), or null. */
export function photoProblem(file: File): string | null {
  if (!PHOTO_TYPES.includes(file.type)) return "Choose a JPEG, PNG or WebP photo.";
  if (file.size > MAX_PHOTO_BYTES) return "That photo is over 10 MB; choose a smaller one.";
  return null;
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} kB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function EvidenceForm({
  sessionId,
  onSubmitted,
}: {
  sessionId: UUID;
  onSubmitted?: () => void;
}) {
  const submit = useSubmitEvidence(sessionId);
  const [photo, setPhoto] = useState<File | null>(null);
  const [coords, setCoords] = useState<{ lat: number; lng: number } | null>(null);
  // The field-team numbers sit folded away; a submit they fail opens them, so the error shows.
  const [fieldTeamOpen, setFieldTeamOpen] = useState(false);

  const {
    register,
    handleSubmit,
    setValue,
    setFocus,
    control,
    formState: { errors },
    reset,
  } = useForm<FormInput, unknown, FormValues>({
    resolver: zodResolver(SCHEMA),
    defaultValues: {
      water_color: "clear",
      odor: "none",
      algae_present: false,
      dead_fish_count: 0,
      rainfall_mm: 0,
      complaints_count: 0,
      notes: "",
      reporter_name: "",
    },
  });
  // useWatch subscribes only these fields (and keeps the form compatible with React Compiler).
  const [waterColor, odor, algaePresent] = useWatch({
    control,
    name: ["water_color", "odor", "algae_present"],
  });

  const onLocate = () => {
    if (!("geolocation" in navigator)) {
      toast.error("Geolocation isn’t available in this browser.");
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setCoords({ lat: pos.coords.latitude, lng: pos.coords.longitude });
        toast.success("Location captured");
      },
      () => toast.error("Couldn’t read location"),
      { enableHighAccuracy: true, timeout: 8000 },
    );
  };

  const onSubmit = handleSubmit(
    async (values) => {
      try {
        const saved = await submit.mutateAsync({
          payload: {
            ...values,
            latitude: coords?.lat ?? null,
            longitude: coords?.lng ?? null,
          },
          photo,
        });
        toast.success(
          saved.verified
            ? "Saved. The assessment is being scored again with it."
            : "Saved as an unverified observation. It is shown with the assessment and counts in the score once the operator confirms it.",
        );
        reset();
        setPhoto(null);
        onSubmitted?.();
      } catch (error) {
        const message = error instanceof Error ? error.message : "Submission failed";
        toast.error(message);
      }
    },
    (invalid) => {
      const folded = invalid.rainfall_mm
        ? "rainfall_mm"
        : invalid.complaints_count
          ? "complaints_count"
          : null;
      if (!folded) return;
      setFieldTeamOpen(true);
      // The form focuses the first error itself, unless that field was hidden in the fold.
      if (Object.keys(invalid).every((k) => k === "rainfall_mm" || k === "complaints_count")) {
        window.requestAnimationFrame(() => setFocus(folded));
      }
    },
  );

  return (
    <form onSubmit={onSubmit} className="space-y-6">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Field id="water-color" label="Water colour" error={errors.water_color?.message}>
          <Select
            value={waterColor}
            onValueChange={(v) => setValue("water_color", v as WaterColor)}
          >
            <SelectTrigger id="water-color" className="capitalize">
              <SelectValue placeholder="Pick a color" />
            </SelectTrigger>
            <SelectContent>
              {COLOR_OPTIONS.map((c) => (
                <SelectItem key={c} value={c} className="capitalize">
                  {c}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </Field>
        <Field id="odor" label="Smell" error={errors.odor?.message}>
          <Select value={odor} onValueChange={(v) => setValue("odor", v as Odor)}>
            <SelectTrigger id="odor" className="capitalize">
              <SelectValue placeholder="Pick an odor" />
            </SelectTrigger>
            <SelectContent>
              {ODOR_OPTIONS.map((o) => (
                <SelectItem key={o} value={o} className="capitalize">
                  {o}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </Field>
      </div>

      <Field id="algae" label="Algae visible">
        <div className="flex items-center gap-3">
          <Switch
            id="algae"
            checked={algaePresent}
            onCheckedChange={(v) => setValue("algae_present", v)}
          />
          <span className="text-sm text-muted-foreground">{algaePresent ? "Yes" : "No"}</span>
        </div>
      </Field>

      <Field id="dead-fish" label="Dead fish seen" error={errors.dead_fish_count?.message}>
        <Input id="dead-fish" type="number" min={0} {...register("dead_fish_count")} />
      </Field>

      {/* Numbers a field team records; a visitor reports what they saw (QA doc 28). */}
      <details
        className="rounded-md border border-border p-3"
        open={fieldTeamOpen}
        onToggle={(e) => setFieldTeamOpen(e.currentTarget.open)}
      >
        <summary className="cursor-pointer text-sm font-medium">
          For field teams: rain and complaints
        </summary>
        <div className="mt-3 grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Field
            id="rainfall"
            label="Rain in the last 24 h (mm)"
            labelLines={2}
            error={errors.rainfall_mm?.message}
          >
            <Input id="rainfall" type="number" min={0} step="0.1" {...register("rainfall_mm")} />
          </Field>
          <Field
            id="complaints"
            label="Complaints from the public"
            labelLines={2}
            error={errors.complaints_count?.message}
          >
            <Input id="complaints" type="number" min={0} {...register("complaints_count")} />
          </Field>
        </div>
      </details>

      <Field id="notes" label="Notes" error={errors.notes?.message}>
        <Textarea
          id="notes"
          rows={4}
          placeholder="Anything else the field team needs to remember…"
          {...register("notes")}
        />
      </Field>

      <Field id="reporter" label="Your name (optional)" error={errors.reporter_name?.message}>
        <Input id="reporter" placeholder="Your name" {...register("reporter_name")} />
      </Field>

      <Field id="photo" label="Photo (optional)">
        <div className="flex flex-wrap items-center gap-3">
          <label
            htmlFor="photo"
            className="inline-flex cursor-pointer items-center gap-2 rounded-md border border-border bg-card px-3 py-2 text-sm font-medium transition-colors focus-within:ring-4 focus-within:ring-ring hover:bg-secondary"
          >
            <Camera className="size-4" aria-hidden />
            {photo ? "Choose another photo" : "Add a photo"}
            <input
              id="photo"
              type="file"
              accept="image/jpeg,image/png,image/webp"
              capture="environment"
              className="sr-only"
              onChange={(e) => {
                const file = e.target.files?.[0] ?? null;
                const problem = file ? photoProblem(file) : null;
                if (problem) {
                  toast.error(problem);
                  e.target.value = "";
                  return;
                }
                setPhoto(file);
              }}
            />
          </label>
          <span className="text-sm text-muted-foreground">
            {photo
              ? `${photo.name} · ${formatBytes(photo.size)}`
              : "JPEG, PNG or WebP, up to 10 MB"}
          </span>
        </div>
      </Field>

      <Field id="locate" label="Where it was seen (optional)">
        <div className="flex items-center gap-3">
          <Button id="locate" type="button" size="sm" variant="outline" onClick={onLocate}>
            <LocateFixed className="size-4" aria-hidden /> Use my location
          </Button>
          {coords ? (
            <span className="font-mono text-xs text-muted-foreground">
              {coords.lat.toFixed(5)}, {coords.lng.toFixed(5)}
            </span>
          ) : (
            <span className="text-sm text-muted-foreground">Not attached</span>
          )}
        </div>
      </Field>

      <div className="flex items-center gap-3">
        <Button type="submit" disabled={submit.isPending}>
          {submit.isPending ? (
            <Loader2 className="size-4 animate-spin" />
          ) : (
            <Check className="size-4" />
          )}
          {submit.isPending ? "Saving…" : "Save the observation"}
        </Button>
        {submit.isSuccess && !submit.isPending ? (
          <span className="eyebrow text-risk-low-fg dark:text-risk-low">
            {submit.data.verified ? "Recorded" : "Recorded, unverified"}
          </span>
        ) : null}
      </div>
    </form>
  );
}

/** A labelled control: `id` ties the label to the control (screen readers announce it). */
function Field({
  id,
  label,
  children,
  error,
  labelLines = 1,
}: {
  id: string;
  label: string;
  children: React.ReactNode;
  error?: string;
  /** Lines of label to reserve from 640 px up, so fields in a row line up. */
  labelLines?: 1 | 2;
}) {
  return (
    <div className="space-y-2">
      <Label htmlFor={id} className={cn(labelLines === 2 && "sm:flex sm:min-h-[2lh] sm:items-end")}>
        {label}
      </Label>
      {children}
      {error ? (
        <p role="alert" className="text-sm text-risk-high-fg dark:text-risk-high">
          {error}
        </p>
      ) : null}
    </div>
  );
}
