import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import UpdatePanel from "./UpdatePanel.jsx";

function stubFetch(handler) {
  const calls = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url, options = {}) => {
      const path = new URL(url).pathname;
      calls.push({ path, method: options.method ?? "GET", hasBody: Boolean(options.body) });
      return handler(path);
    }),
  );
  return calls;
}

async function pickFiles() {
  await userEvent.upload(screen.getByLabelText("Pacchetto (.deb)"), new File(["deb"], "dedalo_2.2.0_amd64.deb"));
  await userEvent.upload(screen.getByLabelText("Firma (.sig)"), new File(["sig"], "dedalo_2.2.0_amd64.deb.sig"));
}

describe("UpdatePanel", () => {
  it("enables the button only with both files", async () => {
    stubFetch(() => new Response("{}"));
    render(<UpdatePanel onLogout={vi.fn()} />);
    const button = screen.getByRole("button", { name: "Installa l'aggiornamento" });
    expect(button).toBeDisabled();

    await userEvent.upload(screen.getByLabelText("Pacchetto (.deb)"), new File(["deb"], "a.deb"));
    expect(button).toBeDisabled();
    await userEvent.upload(screen.getByLabelText("Firma (.sig)"), new File(["sig"], "a.sig"));
    expect(button).toBeEnabled();
  });

  it("shows the reason when the update is rejected and lets the customer retry", async () => {
    stubFetch(() => new Response(JSON.stringify({ detail: "La firma non è valida" }), { status: 400 }));
    render(<UpdatePanel onLogout={vi.fn()} />);

    await pickFiles();
    await userEvent.click(screen.getByRole("button", { name: "Installa l'aggiornamento" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("La firma non è valida");
    expect(screen.getByRole("button", { name: "Installa l'aggiornamento" })).toBeEnabled();
  });

  it("explains the password step once the update is accepted", async () => {
    const calls = stubFetch((path) =>
      path === "/app/update" ? new Response(JSON.stringify({ version: "2.2.0" }), { status: 202 }) : new Response(JSON.stringify({ state: "verifying", message: "" })),
    );
    render(<UpdatePanel onLogout={vi.fn()} />);

    await pickFiles();
    await userEvent.click(screen.getByRole("button", { name: "Installa l'aggiornamento" }));

    expect(await screen.findByText(/File verificato \(versione 2.2.0\)/)).toBeInTheDocument();
    expect(calls.find((call) => call.path === "/app/update").hasBody).toBe(true);
    expect(screen.getByRole("button", { name: "Installa l'aggiornamento" })).toBeDisabled();
  });
});
