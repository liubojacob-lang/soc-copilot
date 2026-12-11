/**
 * URL query-string serialization and quick triage presets for the Alerts workbench.
 *
 * Keeps filter state shareable via URL, preserved across browser refresh / back-navigation,
 * and directly linkable from the Home Dashboard KPIs and severity breakdown.
 */

export type AlertSortField = "created_at" | "severity" | "status" | "title" | "source";
export type AlertSortDir = "asc" | "desc";

export interface AlertFilterUrlState {
  search: string;
  status: string[];
  severity: string[];
  source: string;
  page: number;
  sortField: AlertSortField;
  sortDir: AlertSortDir;
}

export type AlertPresetId = "all" | "highPriorityOpen" | "new" | "investigating" | "escalated";

export interface AlertTriagePreset {
  id: AlertPresetId;
  status: string[];
  severity: string[];
}

export const VALID_ALERT_STATUSES = [
  "new",
  "investigating",
  "escalated",
  "resolved",
  "false_positive",
] as const;

export const VALID_ALERT_SEVERITIES = ["critical", "high", "medium", "low", "info"] as const;

export const VALID_ALERT_SORT_FIELDS: readonly AlertSortField[] = [
  "created_at",
  "severity",
  "status",
  "title",
  "source",
] as const;

export const DEFAULT_SORT_FIELD: AlertSortField = "created_at";
export const DEFAULT_SORT_DIR: AlertSortDir = "desc";

export const ALERT_TRIAGE_PRESETS: readonly AlertTriagePreset[] = [
  {
    id: "all",
    status: [],
    severity: [],
  },
  {
    id: "highPriorityOpen",
    status: ["new", "investigating", "escalated"],
    severity: ["critical", "high"],
  },
  {
    id: "new",
    status: ["new"],
    severity: [],
  },
  {
    id: "investigating",
    status: ["investigating"],
    severity: [],
  },
  {
    id: "escalated",
    status: ["escalated"],
    severity: [],
  },
];

const STATUS_SET = new Set<string>(VALID_ALERT_STATUSES);
const SEVERITY_SET = new Set<string>(VALID_ALERT_SEVERITIES);
const SORT_SET = new Set<string>(VALID_ALERT_SORT_FIELDS);

function parseListParam(raw: string | null, allowlist: Set<string>): string[] {
  if (!raw) return [];
  const seen = new Set<string>();
  const result: string[] = [];
  for (const part of raw.split(",")) {
    const normalized = part.trim().toLowerCase();
    if (normalized && allowlist.has(normalized) && !seen.has(normalized)) {
      seen.add(normalized);
      result.push(normalized);
    }
  }
  return result;
}

export function parseAlertFiltersFromSearchParams(
  params: Pick<URLSearchParams, "get">
): AlertFilterUrlState {
  const search = (params.get("q") ?? params.get("search") ?? "").trim();
  const status = parseListParam(params.get("status"), STATUS_SET);
  const severity = parseListParam(params.get("severity"), SEVERITY_SET);
  const source = (params.get("source") ?? "").trim();

  const rawPage = Number.parseInt(params.get("page") ?? "1", 10);
  const page = Number.isFinite(rawPage) && rawPage >= 1 ? rawPage : 1;

  const rawSort = (params.get("sort") ?? "").trim();
  const sortField: AlertSortField = SORT_SET.has(rawSort)
    ? (rawSort as AlertSortField)
    : DEFAULT_SORT_FIELD;

  const rawDir = (params.get("dir") ?? "").trim().toLowerCase();
  const sortDir: AlertSortDir = rawDir === "asc" || rawDir === "desc" ? rawDir : DEFAULT_SORT_DIR;

  return {
    search,
    status,
    severity,
    source,
    page,
    sortField,
    sortDir,
  };
}

export function serializeAlertFiltersToQuery(state: AlertFilterUrlState): string {
  const params = new URLSearchParams();
  const trimmedSearch = state.search.trim();
  if (trimmedSearch) params.set("q", trimmedSearch);
  if (state.status.length > 0) params.set("status", state.status.join(","));
  if (state.severity.length > 0) params.set("severity", state.severity.join(","));
  if (state.source.trim()) params.set("source", state.source.trim());
  if (state.page > 1) params.set("page", String(state.page));
  if (state.sortField !== DEFAULT_SORT_FIELD) params.set("sort", state.sortField);
  if (state.sortDir !== DEFAULT_SORT_DIR) params.set("dir", state.sortDir);
  return params.toString();
}

function sameStringSet(a: readonly string[], b: readonly string[]): boolean {
  if (a.length !== b.length) return false;
  const setA = new Set(a);
  return b.every((item) => setA.has(item));
}

export function matchAlertPreset(
  state: Pick<AlertFilterUrlState, "search" | "source" | "status" | "severity">
): AlertPresetId | null {
  if (state.search.trim() || state.source.trim()) return null;
  for (const preset of ALERT_TRIAGE_PRESETS) {
    if (
      sameStringSet(state.status, preset.status) &&
      sameStringSet(state.severity, preset.severity)
    ) {
      return preset.id;
    }
  }
  return null;
}
