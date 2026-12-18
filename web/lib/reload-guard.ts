/** True when no reload was recorded or the last one is at least windowMs old (stops a 401 reload loop). */
export function shouldReload(now: number, last: number | null, windowMs = 10000): boolean {
  return last === null || now - last >= windowMs;
}
