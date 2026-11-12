import { describe, expect, it, vi } from "vitest";

import { ApiError, diagnose, getToken, importDiagnosticsCsv, listDiagnostics, login } from "./api.js";

// fetch is the boundary towards the backend: it is the only thing simulated.
function mockFetch(...responses) {
  const fetchMock = vi.fn();
  for (const response of responses) {
    fetchMock.mockResolvedValueOnce(response);
  }
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

function jsonResponse(status, body) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

describe("request", () => {
  it("stores the token at login and sends it on the next calls", async () => {
    const fetchMock = mockFetch(
      jsonResponse(200, { access_token: "abc", token_type: "bearer" }),
      jsonResponse(200, []),
    );

    await login("expert_demo", "expert123");
    await listDiagnostics();

    const [loginUrl, loginOptions] = fetchMock.mock.calls[0];
    expect(loginUrl).toBe("http://backend.test/auth/login");
    expect(String(loginOptions.body)).toBe("username=expert_demo&password=expert123");
    expect(getToken()).toBe("abc");
    expect(fetchMock.mock.calls[1][1].headers.Authorization).toBe("Bearer abc");
  });

  it("drops empty filters from the query string", async () => {
    const fetchMock = mockFetch(jsonResponse(200, []));

    await listDiagnostics({ familyId: 2, cyclePhaseId: null, search: "" });

    expect(fetchMock.mock.calls[0][0]).toBe("http://backend.test/diagnostics?family_id=2");
  });

  it("sends the diagnosis turn with the backend field names", async () => {
    const fetchMock = mockFetch(jsonResponse(200, { status: "no_match" }));

    await diagnose({ familyId: 1, cyclePhaseId: 3, messages: [{ role: "operator", content: "x" }], excludedIds: [4] });

    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({
      family_id: 1,
      cycle_phase_id: 3,
      messages: [{ role: "operator", content: "x" }],
      excluded_diagnostic_ids: [4],
    });
  });

  it("turns an unreachable server into ApiError with status 0", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));

    await expect(listDiagnostics()).rejects.toMatchObject({ name: "ApiError", status: 0 });
  });

  it("logs out on 401 and keeps the backend message", async () => {
    sessionStorage.setItem("dedalo_token", "expired");
    mockFetch(jsonResponse(401, { detail: "Invalid or expired token" }));

    const error = await listDiagnostics().catch((caught) => caught);

    expect(error).toBeInstanceOf(ApiError);
    expect(error.message).toBe("Invalid or expired token");
    expect(getToken()).toBeNull();
  });

  it("joins validation messages and keeps the CSV report as detail", async () => {
    mockFetch(
      jsonResponse(400, { detail: [{ loc: ["body", "x"], msg: "too short" }, { loc: ["body", "y"], msg: "required" }] }),
      jsonResponse(400, { detail: { errors: [{ row: 2, message: "bad" }] } }),
    );

    await expect(listDiagnostics()).rejects.toThrow("too short; required");
    const error = await importDiagnosticsCsv(new File(["a"], "kb.csv"), { dryRun: true }).catch((caught) => caught);
    expect(error.message).toBe("Il file contiene errori: nessuna riga è stata salvata.");
    expect(error.detail).toEqual({ errors: [{ row: 2, message: "bad" }] });
  });
});
