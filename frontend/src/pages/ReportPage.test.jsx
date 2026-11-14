import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import ReportPage from "./ReportPage.jsx";

const SESSION = {
  conversation_id: "3b241101-e2bb-4255-8caf-4136c566a962",
  username: "op",
  family_id: null,
  family_name: null,
  cycle_phase_id: null,
  station_code: "ST10",
  machine_code: "ROB-10",
  started_at: "2026-11-14T10:00:00",
  last_status: "no_match",
  last_confidence: null,
  outcome: "open",
  outcome_note: null,
  turns: [{ turn_index: 0, operator_text: "il robot fischia" }],
};
const REPORT = {
  consultations: 1,
  outcomes: [{ outcome: "open", sessions: 1, percentage: 100 }],
  no_match: 1,
  no_match_percentage: 100,
  most_used: [],
  never_used: [],
};

function mockBackend() {
  const calls = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url, options = {}) => {
      const parsed = new URL(url);
      calls.push({ path: parsed.pathname, search: parsed.search, method: options.method ?? "GET", body: options.body ? JSON.parse(options.body) : null });
      const routes = {
        "/families": [],
        "/assets": [],
        "/components": [],
        "/reports/usage": REPORT,
        "/reports/unanswered": [SESSION],
        "/diagnostics": { id: 50 },
      };
      return new Response(JSON.stringify(routes[parsed.pathname] ?? {}), { status: 200 });
    }),
  );
  return calls;
}

describe("ReportPage", () => {
  it("turns a search into a diagnosis and sends the search id to delete it", async () => {
    const calls = mockBackend();
    render(
      <MemoryRouter>
        <ReportPage user={{ id: 1, username: "exp", role: "expert" }} onLogout={vi.fn()} />
      </MemoryRouter>,
    );

    await userEvent.click(await screen.findByRole("button", { name: "Crea diagnosi da questa ricerca" }));
    // The symptom comes from what the operator wrote.
    expect(screen.getByLabelText("Sintomo")).toHaveValue("il robot fischia");
    await userEvent.type(screen.getByLabelText("Componente (testo mostrato all'operatore)"), "Riduttore");
    await userEvent.type(screen.getByLabelText("Causa probabile"), "Cuscinetto usurato");
    await userEvent.type(screen.getByLabelText("Soluzione consigliata"), "Sostituire il cuscinetto");
    await userEvent.click(screen.getByRole("button", { name: "Salva" }));
    await userEvent.click(screen.getByRole("button", { name: "Lascia in revisione" }));

    await screen.findByRole("status");
    const created = calls.find((call) => call.path === "/diagnostics" && call.method === "POST");
    expect(created.search).toBe(`?source_conversation_id=${SESSION.conversation_id}`);
    expect(created.body).toMatchObject({ symptom_description: "il robot fischia", validation_status: "draft" });
  });

  it("discards a search after confirmation", async () => {
    const calls = mockBackend();
    vi.spyOn(window, "confirm").mockReturnValue(true);
    render(
      <MemoryRouter>
        <ReportPage user={{ id: 1, username: "exp", role: "expert" }} onLogout={vi.fn()} />
      </MemoryRouter>,
    );

    await userEvent.click(await screen.findByRole("button", { name: "Scarta" }));

    await screen.findByText("Ricerca scartata.");
    expect(calls.some((call) => call.method === "DELETE" && call.path === `/diagnosis/sessions/${SESSION.conversation_id}`)).toBe(true);
  });
});
