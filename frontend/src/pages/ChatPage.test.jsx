import { render as renderInDom, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import ChatPage from "./ChatPage.jsx";

// Only fetch, the boundary towards the backend, is simulated: one answer per path.
function mockBackend(routes) {
  const calls = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url, options = {}) => {
      const path = new URL(url).pathname;
      calls.push({ path, method: options.method ?? "GET", body: options.body ? JSON.parse(options.body) : null });
      // Any outcome is accepted: the page shows only that it was saved.
      const body = path.endsWith("/outcome") ? {} : routes[path];
      return new Response(JSON.stringify(body ?? { detail: "Not found" }), { status: body === undefined ? 404 : 200 });
    }),
  );
  return calls;
}

// The top bar uses router links: pages are rendered inside an in-memory router.
function render(element) {
  return renderInDom(<MemoryRouter>{element}</MemoryRouter>);
}

const CONFIGURED = { configured: true, plant: { code: "STAB-01" }, line: { id: 2, code: "L1", name: "Linea 1" } };
const ASSETS = [
  { id: 2, parent_id: 1, asset_type: "line", code: "L1", name: "Linea 1", is_active: true },
  { id: 3, parent_id: 2, asset_type: "station", code: "ST10", name: "Assemblaggio", is_active: true },
  { id: 5, parent_id: 3, asset_type: "machine", code: "ROB-10", name: "Robot", is_active: true },
];
const OPERATOR = { username: "op", role: "operator" };

describe("ChatPage", () => {
  it("tells an operator to ask an expert when plant and line are missing", async () => {
    mockBackend({ "/families": [], "/assets": [], "/installation": { configured: false, plant: null, line: null } });

    render(<ChatPage user={OPERATOR} onLogout={vi.fn()} />);

    expect(await screen.findByRole("alert")).toHaveTextContent("chiedi a un esperto");
    expect(screen.getByRole("textbox")).toBeDisabled();
  });

  it("shows the one-time form to an expert when plant and line are missing", async () => {
    mockBackend({ "/families": [], "/assets": [], "/installation": { configured: false, plant: null, line: null } });

    render(<ChatPage user={{ username: "exp", role: "expert" }} onLogout={vi.fn()} />);

    expect(await screen.findByRole("heading", { name: "Imposta stabilimento e linea" })).toBeInTheDocument();
  });

  it("needs station and machine, then sends them with family 'all' by default", async () => {
    const calls = mockBackend({
      "/families": [],
      "/assets": ASSETS,
      "/installation": CONFIGURED,
      "/diagnosis": { status: "no_match", mode: "deterministic", message: "Nessuna", hypotheses: [] },
    });
    render(<ChatPage user={OPERATOR} onLogout={vi.fn()} />);

    const box = await screen.findByPlaceholderText("Seleziona prima stazione e macchina");
    expect(box).toBeDisabled();
    await userEvent.selectOptions(await screen.findByLabelText("Stazione"), "ST10 · Assemblaggio");
    await userEvent.selectOptions(screen.getByLabelText("Macchina"), "ROB-10 · Robot");
    await userEvent.type(screen.getByPlaceholderText("Descrivi il sintomo osservato..."), "il robot si ferma{Enter}");

    await screen.findByText(/il robot si ferma/);
    const diagnosis = calls.find((call) => call.path === "/diagnosis");
    expect(diagnosis.body).toMatchObject({ family_id: null, station_asset_id: 3, machine_asset_id: 5 });
  });

  it("keeps one conversation id per conversation and logs the outcome under it", async () => {
    const calls = mockBackend({
      "/families": [],
      "/assets": ASSETS,
      "/installation": CONFIGURED,
      "/diagnosis": { status: "no_match", mode: "deterministic", message: "Nessuna", hypotheses: [] },
    });
    render(<ChatPage user={OPERATOR} onLogout={vi.fn()} />);
    await userEvent.selectOptions(await screen.findByLabelText("Stazione"), "ST10 · Assemblaggio");
    await userEvent.selectOptions(screen.getByLabelText("Macchina"), "ROB-10 · Robot");

    await userEvent.type(screen.getByPlaceholderText("Descrivi il sintomo osservato..."), "primo{Enter}");
    await userEvent.type(await screen.findByPlaceholderText("Rispondi o aggiungi dettagli sul sintomo..."), "secondo{Enter}");
    await userEvent.click(await screen.findByRole("button", { name: "Non risolto" }));
    await screen.findByRole("status");
    await userEvent.click(screen.getByRole("button", { name: "Nuova conversazione" }));
    await userEvent.type(screen.getByPlaceholderText("Descrivi il sintomo osservato..."), "terzo{Enter}");
    await screen.findByText("terzo");

    const turns = calls.filter((call) => call.path === "/diagnosis").map((call) => call.body.conversation_id);
    const outcome = calls.find((call) => call.path.endsWith("/outcome"));
    expect(turns[0]).toBe(turns[1]);
    expect(turns[2]).not.toBe(turns[0]);
    expect(outcome.path).toBe(`/diagnosis/sessions/${turns[0]}/outcome`);
    expect(outcome.body).toEqual({ outcome: "not_resolved", note: null });
  }, 20000);
});
