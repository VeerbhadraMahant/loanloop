export const MAX_PROXY_BODY = 5 * 1024 * 1024;

/** True when a Content-Length header is non-numeric or above max; a missing header passes (the buffered size is checked too). */
export function tooLarge(contentLength: string | null, max = MAX_PROXY_BODY): boolean {
  if (contentLength === null || contentLength === "") return false;
  const n = Number(contentLength);
  return !Number.isFinite(n) || n > max;
}
