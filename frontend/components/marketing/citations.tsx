const SOURCES = [
  "ESA Copernicus",
  "Sentinel-2 L2A",
  "Microsoft Planetary Computer",
  "Google Gemini",
  "USGS Landsat",
  "NASA POWER",
  "ESA WorldCover",
  "JRC Global Surface Water",
  "OpenStreetMap",
  "OpenFreeMap",
  "MapLibre GL",
];

/**
 * The open data and free services AquaLens is built on, as a moving ticker right under the hero.
 * Each item carries its own trailing space, so one set is exactly half the track and the loop has
 * no seam. It pauses while the pointer is over it; with reduced motion it wraps and stands still.
 */
export function CitationsMarquee() {
  return (
    <section
      aria-label="Built on open data and free infrastructure"
      className="border-y border-border bg-surface-1/60 py-8"
    >
      <p className="text-center font-mono text-xs tracking-[0.18em] text-muted-foreground uppercase">
        Built on open data and free infrastructure
      </p>
      <div className="group mt-5 overflow-hidden mask-fade-r">
        <ul className="flex w-max animate-marquee items-center will-change-transform group-hover:[animation-play-state:paused] motion-reduce:w-auto motion-reduce:animate-none motion-reduce:flex-wrap motion-reduce:justify-center motion-reduce:gap-y-3">
          {[...SOURCES, ...SOURCES].map((s, i) => (
            <li
              key={`${s}-${i}`}
              aria-hidden={i >= SOURCES.length}
              className={`flex items-center gap-10 pr-10 font-mono text-sm tracking-wider whitespace-nowrap text-foreground/70 uppercase ${i >= SOURCES.length ? "motion-reduce:hidden" : ""}`}
            >
              {s}
              <span className="size-1.5 rotate-45 rounded-[1px] bg-primary/60" aria-hidden />
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}
