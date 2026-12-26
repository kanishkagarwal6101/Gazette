export const CLOCK_START = "2025-12-01";
export const CLOCK_END = "2027-06-01";
export const WINDOWS = [
  { open: "2026-01-01", close: "2026-02-02", label: "winter 2026" },
  { open: "2026-06-15", close: "2026-09-01", label: "summer 2026" },
];
export const CLOCK_JUMPS = [
  { stamp: "2026-01-15", label: "15 Jan" },
  { stamp: "2026-02-03", label: "3 Feb" },
  { stamp: "2026-08-15", label: "15 Aug" },
  { stamp: "2026-09-01", label: "1 Sep" },
  { stamp: "2026-10-01", label: "1 Oct" },
];

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export function todayStamp() {
  return new Date().toISOString().slice(0, 10);
}

export function clampStamp(value) {
  const today = todayStamp();
  if (!value || !/^\d{4}-\d{2}-\d{2}$/.test(value)) {
    return today;
  }
  if (value < CLOCK_START) {
    return CLOCK_START;
  }
  if (value > CLOCK_END) {
    return CLOCK_END;
  }
  return value;
}

export function formatDay(stamp) {
  const date = new Date(`${stamp}T00:00:00Z`);
  return `${date.getUTCDate()} ${MONTHS[date.getUTCMonth()]} ${date.getUTCFullYear()}`;
}

export function formatPublished(iso) {
  if (!iso) {
    return "";
  }
  return formatDay(iso.slice(0, 10));
}

export function asOfEnd(stamp) {
  return `${stamp}T23:59:59.000Z`;
}

export function dayCount(fromStamp, toStamp) {
  const start = Date.parse(`${fromStamp}T00:00:00Z`);
  const end = Date.parse(`${toStamp}T00:00:00Z`);
  return Math.round((end - start) / 86400000);
}

export function stampFromOffset(offset) {
  const start = Date.parse(`${CLOCK_START}T00:00:00Z`);
  return new Date(start + offset * 86400000).toISOString().slice(0, 10);
}

export function withAsOf(path, asOf, extra = {}) {
  const url = new URL(path, "http://gazette.local");
  url.searchParams.set("as_of", asOf);
  for (const [key, value] of Object.entries(extra)) {
    if (value) {
      url.searchParams.set(key, value);
    }
  }
  return `${url.pathname}${url.search}`;
}
