import { describe, it, expect } from "vitest";
import {
  ALERT_TRIAGE_PRESETS,
  matchAlertPreset,
  parseAlertFiltersFromSearchParams,
  serializeAlertFiltersToQuery,
} from "@/lib/alertFiltersUrl";

describe("alertFiltersUrl", () => {
  it("parses multi-value severity/status, search, page, and sort from URLSearchParams", () => {
    const params = new URLSearchParams(
      "q=10.0.0.5&severity=critical,HIGH,invalid,high&status=new,investigating&page=3&sort=severity&dir=asc"
    );
    const parsed = parseAlertFiltersFromSearchParams(params);
    expect(parsed).toEqual({
      search: "10.0.0.5",
      severity: ["critical", "high"],
      status: ["new", "investigating"],
      source: "",
      page: 3,
      sortField: "severity",
      sortDir: "asc",
    });
  });

  it("falls back safely on invalid page/sort/dir values", () => {
    const params = new URLSearchParams("page=-5&sort=unknown&dir=sideways");
    const parsed = parseAlertFiltersFromSearchParams(params);
    expect(parsed.page).toBe(1);
    expect(parsed.sortField).toBe("created_at");
    expect(parsed.sortDir).toBe("desc");
  });

  it("omits defaults when serializing to query string", () => {
    const query = serializeAlertFiltersToQuery({
      search: "",
      status: [],
      severity: [],
      source: "",
      page: 1,
      sortField: "created_at",
      sortDir: "desc",
    });
    expect(query).toBe("");
  });

  it("round-trips non-default filters cleanly", () => {
    const state = {
      search: "lsass",
      status: ["new", "escalated"],
      severity: ["critical", "high"],
      source: "wazuh",
      page: 2,
      sortField: "severity" as const,
      sortDir: "asc" as const,
    };
    const query = serializeAlertFiltersToQuery(state);
    expect(parseAlertFiltersFromSearchParams(new URLSearchParams(query))).toEqual(state);
  });

  it("matches quick triage presets regardless of array order", () => {
    expect(
      matchAlertPreset({
        search: "",
        source: "",
        status: ["escalated", "new", "investigating"],
        severity: ["high", "critical"],
      })
    ).toBe("highPriorityOpen");

    expect(
      matchAlertPreset({
        search: "10.0.0.1",
        source: "",
        status: ["new"],
        severity: [],
      })
    ).toBeNull();

    for (const preset of ALERT_TRIAGE_PRESETS) {
      expect(
        matchAlertPreset({
          search: "",
          source: "",
          status: preset.status,
          severity: preset.severity,
        })
      ).toBe(preset.id);
    }
  });
});
