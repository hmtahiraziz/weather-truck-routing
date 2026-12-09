export function formatDuration(seconds: number): string {
  const mins = Math.round(seconds / 60);
  const h = Math.floor(mins / 60);
  const m = mins % 60;
  return h ? `${h}h ${String(m).padStart(2, "0")}m` : `${m}m`;
}

export function formatMiles(miles: number): string {
  return `${Math.round(miles).toLocaleString()} mi`;
}

const timeFmt = new Intl.DateTimeFormat(undefined, {
  weekday: "short",
  hour: "numeric",
  minute: "2-digit",
});
const tzFmt = new Intl.DateTimeFormat(undefined, { timeZoneName: "short" });

/** "Wed 3:40 PM" in the viewer's time zone. */
export function formatTime(iso: string | number | Date): string {
  return timeFmt.format(new Date(iso));
}

/** The viewer's short time-zone name, e.g. "MST". */
export function timeZoneName(): string {
  return tzFmt.formatToParts(new Date()).find((p) => p.type === "timeZoneName")?.value ?? "";
}

/** Value for <input type="datetime-local"> from a Date, in local time. */
export function toLocalInputValue(d: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

/** The next half hour, at least 15 minutes from now: a sensible default departure. */
export function defaultDeparture(now = new Date()): Date {
  const d = new Date(now.getTime() + 15 * 60_000);
  d.setSeconds(0, 0);
  d.setMinutes(d.getMinutes() < 30 ? 30 : 60);
  return d;
}
