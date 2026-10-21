import { useId } from "react";

import { cn } from "@/lib/utils";

/** A labelled row of toggle buttons, one pressed; wraps on a narrow screen. */
export function FilterGroup<T extends string>({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: T | null;
  options: { value: T; label: string }[];
  onChange: (value: T) => void;
}) {
  // A generated id: one built from the label would break on a space or a repeated label.
  const labelId = useId();
  return (
    <div className="flex max-w-full flex-wrap items-center gap-x-2 gap-y-1">
      <span className="text-sm text-muted-foreground" id={labelId}>
        {label}
      </span>
      <div
        role="group"
        aria-labelledby={labelId}
        className="inline-flex max-w-full flex-wrap rounded-lg border border-border bg-card p-1"
      >
        {options.map((option) => {
          const active = (value ?? options[0]?.value) === option.value;
          return (
            <button
              key={option.value}
              type="button"
              onClick={() => onChange(option.value)}
              aria-pressed={active}
              className={cn(
                "rounded-md px-2 py-1 text-sm transition-colors sm:px-2.5",
                active
                  ? "bg-secondary text-foreground"
                  : "text-muted-foreground hover:text-foreground",
              )}
            >
              {option.label}
            </button>
          );
        })}
      </div>
    </div>
  );
}
