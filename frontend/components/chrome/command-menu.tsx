"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { Droplet, History, LayoutGrid, Plus, Settings } from "lucide-react";

import {
  Command,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
  CommandSeparator,
  CommandShortcut,
} from "@/components/ui/command";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { api } from "@/lib/api-client";
import { waterBodyTitle } from "@/lib/location";
import { queryKeys } from "@/lib/query-keys";

export function CommandMenu() {
  const [open, setOpen] = useState(false);
  const router = useRouter();
  // Water bodies are loaded when the palette opens (not on every page view, the public pages too).
  const waterBodies = useQuery({
    queryKey: queryKeys.waterBodies,
    queryFn: api.listWaterBodies,
    enabled: open,
  });

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setOpen((o) => !o);
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, []);

  const go = (path: string) => {
    setOpen(false);
    router.push(path);
  };

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogContent className="max-w-xl gap-0 overflow-hidden p-0">
        <DialogTitle className="sr-only">Command palette</DialogTitle>
        <DialogDescription className="sr-only">
          Search for a water body or a page, or start a new assessment.
        </DialogDescription>
        <Command shouldFilter>
          <CommandInput placeholder="Find a water body or a page…" />
          <CommandList>
            <CommandEmpty>No results.</CommandEmpty>
            <CommandGroup heading="Actions">
              <CommandItem onSelect={() => go("/monitor")}>
                <Plus className="size-4" />
                New assessment
                <CommandShortcut>N</CommandShortcut>
              </CommandItem>
            </CommandGroup>
            {waterBodies.data?.length ? (
              <>
                <CommandSeparator />
                <CommandGroup heading="Water bodies">
                  {waterBodies.data.map((wb) => (
                    <CommandItem
                      key={wb.id}
                      value={`water ${wb.name} ${wb.id}`}
                      onSelect={() => go(`/water-bodies/${wb.id}`)}
                    >
                      <Droplet className="size-4" />
                      {waterBodyTitle({ name: wb.name })}
                    </CommandItem>
                  ))}
                </CommandGroup>
              </>
            ) : null}
            <CommandSeparator />
            <CommandGroup heading="Navigate">
              <CommandItem onSelect={() => go("/dashboard")}>
                <LayoutGrid className="size-4" />
                Overview
              </CommandItem>
              <CommandItem onSelect={() => go("/sessions")}>
                <History className="size-4" />
                Assessments
              </CommandItem>
              <CommandItem onSelect={() => go("/water-bodies")}>
                <Droplet className="size-4" />
                All water bodies
              </CommandItem>
              <CommandItem onSelect={() => go("/settings")}>
                <Settings className="size-4" />
                Settings
              </CommandItem>
            </CommandGroup>
            <CommandSeparator />
            <CommandGroup heading="Learn">
              <CommandItem onSelect={() => go("/verified")}>How the science is checked</CommandItem>
              <CommandItem onSelect={() => go("/methodology")}>Methodology</CommandItem>
              <CommandItem onSelect={() => go("/limitations")}>Limitations</CommandItem>
              <CommandItem onSelect={() => go("/about")}>About</CommandItem>
            </CommandGroup>
          </CommandList>
        </Command>
      </DialogContent>
    </Dialog>
  );
}
