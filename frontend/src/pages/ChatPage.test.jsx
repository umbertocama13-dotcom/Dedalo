import { render as renderInDom, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { REGISTRY } from "../testing/registry.js";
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

const OPERATOR = { username: "op", role: "operator" };
const NO_MATCH = { status: "no_match", mode: "deterministic", message: "Nessuna", hypotheses: [] };
const FOUND = {
  status: "hypotheses",
  confidence: "high",
  mode: "deterministic",
  message: "ok",
  unknown_probability: 10,
  hypotheses: [
    {
      problem_id: 7,
      description: "Il robot non posiziona il pezzo",
      score: 0.9,
      probability: 90,
      causes: [
        { position: 3, description: "Riferimenti persi", resolved_count: 2, solutions: [{ position: 1, description: "Presa riferimenti" }] },
        { position: 1, description: "Pezzo preso male", resolved_count: 0, solutions: [{ position: 1, description: "Serrare le chele" }] },
      ],
    },
  ],
};

describe("ChatPage", () => {
  afterEach(() => localStorage.clear());

  it("needs the line, then sends line, component, model and variant", async () => {
    const calls = mockBackend({ "/registry": REGISTRY, "/chat": NO_MATCH });
    render(<ChatPage user={OPERATOR} onLogout={vi.fn()} />);

    expect(await screen.findByPlaceholderText("Scegli prima la linea della postazione")).toBeDisabled();
    await userEvent.selectOptions(screen.getByLabelText("Linea"), "L01 · Assemblaggio");
    await userEvent.selectOptions(screen.getByLabelText("Componente"), "R20 · Robot avvitatore");
    await userEvent.selectOptions(screen.getByLabelText("Modello"), "Motore 4500");
    await userEvent.selectOptions(screen.getByLabelText("Variante"), "M-4501");
    await userEvent.type(screen.getByPlaceholderText("Descrivi il problema osservato..."), "il robot si ferma{Enter}");

    await screen.findByText(/il robot si ferma/);
    const turn = calls.find((call) => call.path === "/chat");
    expect(turn.body).toMatchObject({ line_id: 1, component_id: 121, model_id: 100, variant_id: 102, excluded_problem_ids: [] });
  });

  it("offers only the components and models of the chosen line", async () => {
    mockBackend({ "/registry": REGISTRY });
    render(<ChatPage user={OPERATOR} onLogout={vi.fn()} />);

    await userEvent.selectOptions(await screen.findByLabelText("Linea"), "L02 · Lavorazioni");

    const models = [...screen.getByLabelText("Modello").options].map((option) => option.textContent);
    expect(models).toEqual(["Tutti", "Albero A20", "Motore 4500"]);
    const components = [...screen.getByLabelText("Componente").options].map((option) => option.textContent);
    expect(components).toEqual(["Tutti (non so)", "R10 · Robot di carico"]);
    // An inactive line is never offered.
    expect(screen.queryByRole("option", { name: "L03 · Dismessa" })).not.toBeInTheDocument();
  });

  it("remembers the line of the workstation on this PC", async () => {
    mockBackend({ "/registry": REGISTRY });
    const first = render(<ChatPage user={OPERATOR} onLogout={vi.fn()} />);
    await userEvent.selectOptions(await screen.findByLabelText("Linea"), "L02 · Lavorazioni");
    first.unmount();

    render(<ChatPage user={OPERATOR} onLogout={vi.fn()} />);

    expect(await screen.findByPlaceholderText("Descrivi il problema osservato...")).toBeEnabled();
    expect(screen.getByLabelText("Linea")).toHaveValue("2");
  });

  it("ignores a remembered line that is no longer active", async () => {
    localStorage.setItem("dedalo_line_id", "3");
    mockBackend({ "/registry": REGISTRY });

    render(<ChatPage user={OPERATOR} onLogout={vi.fn()} />);

    expect(await screen.findByPlaceholderText("Scegli prima la linea della postazione")).toBeDisabled();
  });

  it("shows the causes in the order of the answer and logs which cause and solution solved it", async () => {
    localStorage.setItem("dedalo_line_id", "1");
    const calls = mockBackend({ "/registry": REGISTRY, "/chat": FOUND });
    render(<ChatPage user={OPERATOR} onLogout={vi.fn()} />);

    await userEvent.type(await screen.findByPlaceholderText("Descrivi il problema osservato..."), "il robot sbaglia{Enter}");

    expect(await screen.findByText("Il robot non posiziona il pezzo", { selector: ".component" })).toBeInTheDocument();
    const causes = screen.getAllByText(/^Causa \d:/).map((element) => element.textContent);
    expect(causes).toEqual(["Causa 3:", "Causa 1:"]);
    expect(screen.getByText("ha risolto 2 volte")).toBeInTheDocument();

    await userEvent.selectOptions(screen.getByLabelText("Causa che ha risolto"), "1. Pezzo preso male");
    await userEvent.click(screen.getByRole("button", { name: "Risolto così" }));
    await screen.findByRole("status");

    const turn = calls.find((call) => call.path === "/chat");
    const outcome = calls.find((call) => call.path.endsWith("/outcome"));
    expect(outcome.path).toBe(`/chat/sessions/${turn.body.conversation_id}/outcome`);
    expect(outcome.body).toEqual({
      outcome: "resolved",
      resolved_problem_id: 7,
      resolved_cause_position: 1,
      resolved_solution_position: 1,
      note: null,
    });
  });

  it("starts a new conversation when the context changes", async () => {
    localStorage.setItem("dedalo_line_id", "1");
    const calls = mockBackend({ "/registry": REGISTRY, "/chat": NO_MATCH });
    render(<ChatPage user={OPERATOR} onLogout={vi.fn()} />);

    await userEvent.type(await screen.findByPlaceholderText("Descrivi il problema osservato..."), "primo{Enter}");
    await screen.findByText("primo");
    await userEvent.selectOptions(screen.getByLabelText("Componente"), "R10 · Robot di carico");
    expect(screen.queryByText("primo")).not.toBeInTheDocument();
    await userEvent.type(screen.getByPlaceholderText("Descrivi il problema osservato..."), "secondo{Enter}");
    await screen.findByText("secondo");

    const ids = calls.filter((call) => call.path === "/chat").map((call) => call.body.conversation_id);
    expect(ids[0]).not.toBe(ids[1]);
  });

  it("tells an operator to ask an expert when there is no line yet", async () => {
    mockBackend({ "/registry": { ...REGISTRY, lines: [] } });

    render(<ChatPage user={OPERATOR} onLogout={vi.fn()} />);

    expect(await screen.findByRole("alert")).toHaveTextContent("chiedi a un esperto");
    expect(screen.getByRole("textbox")).toBeDisabled();
  });
});
