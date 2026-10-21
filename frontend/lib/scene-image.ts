/** The `/{width}x{height}.{format}` segment of a Planetary Computer render URL. */
const SIZE = /\/(\d+)x(\d+)\.(jpg|png|webp)(?=\?|$)/;

/**
 * The same picture rendered ``width`` pixels wide (the height follows the frame), for places that
 * show it small: a list thumbnail needs about a tenth of the full picture's bytes. Never larger
 * than the URL asks for, and unchanged if the URL has no size (backend/app/utils/scene_image.py
 * builds it; backend/tests pin its shape).
 */
export function sceneImageAt(url: string, width: number): string {
  const match = SIZE.exec(url);
  if (!match) return url;
  const [, w, h, format] = match;
  if (width >= Number(w)) return url;
  const height = Math.round((width * Number(h)) / Number(w));
  return url.replace(SIZE, `/${width}x${height}.${format}`);
}
