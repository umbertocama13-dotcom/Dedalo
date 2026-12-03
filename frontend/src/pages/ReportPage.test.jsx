import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { REGISTRY } from "../testing/registry.js";
import ReportPage from "./ReportPage.jsx";

const SESSION = {
  conversation_id: "3b241101-e2bb-4255-8caf-4136c566a962",
  username: "op",
  line_id: 1,
  line_code: "L01",
  component_id: 121,
  component_code: "R20",
  model_name: null,
  variant_code: null,
  started_at: "2026-12-01T10:00:00",
  last_status: "no_match",
  last_confidence: null,
  outcome: "open",
  resolved_problem_id: null,
  outcome_note: null,
  turns: [{ turn_index: 0, operator_text: "il robot fischia" }],
};
const REPORT = {
  consultations: 3,
  outcomes: [{ outcome: "resolved", sessions: 1, percentage: 33.3 }],
  no_match: 1,
  no_match_percentage: 33.3,
  by_line: [{ line_id: 1, line_code: "L01", sessions: 3, resolved: 1, no_match: 1 }],
  most_used: [
    {
      problem_id: 7,
      description: "Il robot non posiziona il pezzo",
      times_resolved: 1,
      causes: [{ position: 3, description: "Riferimenti persi", times_resolved: 1, solutions: [{ position: 2, description: "Presa riferimenti", times_resolved: 1 }] }],
    },
  ],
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
        "/registry": REGISTRY,
        "/chat/reports/usage": REPORT,
        "/chat/reports/unanswered": [SESSION],
        "/problems": { id: 50 },
      };
      return new Response(JSON.stringify(routes[parsed.pathname] ?? {}), { status: 200 });
    }),
  );
  return calls;
}

function renderPage() {
  render(
    <MemoryRouter>
      <ReportPage user={{ id: 1, username: "exp", role: "expert" }} onLogout={vi.fn()} />
    </MemoryRouter>,
  );
}

describe("ReportPage", () => {
  afterEach(() => vi.restoreAllMocks());

  it("shows the causes and solutions that solved the problems, and the searches per line", async () => {
    mockBackend();
    renderPage();

    expect(await screen.findByText(/Causa 3: Riferimenti persi ×1/)).toBeInTheDocument();
    expect(screen.getByText(/Presa riferimenti ×1/)).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "L01" })).toBeInTheDocument();
  });

  it("turns a search into a problem prefilled with its text and context, and deletes the search", async () => {
    const calls = mockBackend();
    renderPage();

    await userEvent.click(await screen.findByRole("button", { name: "Crea problema da questa ricerca" }));
    expect(screen.getByLabelText(/Problema riscontrato/)).toHaveValue("il robot fischia");
    expect(screen.getByRole("checkbox", { name: "L01 · Assemblaggio" })).toBeChecked();
    expect(screen.getByRole("checkbox", { name: "R20 · Robot avvitatore" })).toBeChecked();
    await userEvent.type(screen.getByLabelText("Causa 1"), "Cuscinetto usurato");
    await userEvent.type(screen.getByLabelText("Soluzione 1.1"), "Sostituire il cuscinetto");
    await userEvent.click(screen.getByRole("button", { name: "Salva" }));
    await userEvent.click(screen.getByRole("button", { name: "Convalida subito" }));

    await screen.findByText(/Problema creato/);
    const created = calls.find((call) => call.path === "/problems" && call.method === "POST");
    expect(created.search).toBe(`?source_conversation_id=${SESSION.conversation_id}`);
    expect(created.body).toMatchObject({
      description: "il robot fischia",
      causes: [{ description: "Cuscinetto usurato", solutions: [{ description: "Sostituire il cuscinetto" }] }],
      line_ids: [1],
      component_ids: [121],
      validation_status: "validated",
    });
  });

  it("discards a search after confirmation", async () => {
    const calls = mockBackend();
    vi.spyOn(window, "confirm").mockReturnValue(true);
    renderPage();

    await userEvent.click(await screen.findByRole("button", { name: "Scarta" }));

    await screen.findByText("Ricerca scartata.");
    expect(calls.find((call) => call.method === "DELETE").path).toBe(`/chat/sessions/${SESSION.conversation_id}`);
  });
});
