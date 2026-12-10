import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import UpdatePanel, { DONE_MESSAGE } from "./UpdatePanel.jsx";

function stubFetch(handler) {
  const calls = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url, options = {}) => {
      const path = new URL(url).pathname;
      const allowDowngrade = options.body instanceof FormData ? options.body.get("allow_downgrade") : null;
      calls.push({ path, method: options.method ?? "GET", hasBody: Boolean(options.body), allowDowngrade });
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

  it("shows the spinner while installing, then the success message and closes Dedalo", async () => {
    // Statuses in order: password still asked, installing, installed.
    const statuses = [
      { state: "waiting", message: "" },
      { state: "installing", message: "Installazione della versione 3.0.3..." },
      { state: "done", message: "Dedalo 3.0.3 installato: chiudi e riapri l'applicazione." },
    ];
    const calls = stubFetch((path) => {
      if (path === "/app/update") {
        return new Response(JSON.stringify({ version: "3.0.3" }), { status: 202 });
      }
      if (path === "/app/shutdown") {
        return new Response(JSON.stringify({ message: "Dedalo is closing" }));
      }
      return new Response(JSON.stringify(statuses.length > 1 ? statuses.shift() : statuses[0]));
    });
    render(<UpdatePanel onLogout={vi.fn()} />);

    await pickFiles();
    await userEvent.click(screen.getByRole("button", { name: "Installa l'aggiornamento" }));

    expect(await screen.findByRole("heading", { name: "Aggiornamento in corso" }, { timeout: 6000 })).toBeInTheDocument();
    expect(await screen.findByText(DONE_MESSAGE, {}, { timeout: 6000 })).toBeInTheDocument();
    expect(DONE_MESSAGE).toBe("Aggiornamento completato con successo, chiudere e riaprire l'applicazione");

    await userEvent.click(screen.getByRole("button", { name: "Chiudi Dedalo" }));

    expect(await screen.findByRole("heading", { name: "Dedalo è chiuso" })).toBeInTheDocument();
    expect(calls.some((call) => call.path === "/app/shutdown" && call.method === "POST")).toBe(true);
  }, 20000);

  it("goes back to the form with the reason when the password is cancelled", async () => {
    stubFetch((path) =>
      path === "/app/update"
        ? new Response(JSON.stringify({ version: "3.0.3" }), { status: 202 })
        : new Response(JSON.stringify({ state: "error", message: "Password non inserita: l'aggiornamento non è stato installato." })),
    );
    render(<UpdatePanel onLogout={vi.fn()} />);

    await pickFiles();
    await userEvent.click(screen.getByRole("button", { name: "Installa l'aggiornamento" }));

    expect(await screen.findByRole("alert", {}, { timeout: 5000 })).toHaveTextContent("Password non inserita");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Installa l'aggiornamento" })).toBeEnabled();
  });

  it("says Dedalo stopped answering if the connection is lost during the update", async () => {
    stubFetch((path) => {
      if (path === "/app/update") {
        return new Response(JSON.stringify({ version: "3.0.3" }), { status: 202 });
      }
      throw new TypeError("Failed to fetch");
    });
    render(<UpdatePanel onLogout={vi.fn()} />);

    await pickFiles();
    await userEvent.click(screen.getByRole("button", { name: "Installa l'aggiornamento" }));

    expect(await screen.findByRole("heading", { name: "Dedalo non risponde" }, { timeout: 5000 })).toBeInTheDocument();
  });

  describe("going back to an older version", () => {
    const OLDER = { message: "La versione 1.0.0 è più vecchia di quella installata (3.0.4).", installed_version: "3.0.4", version: "1.0.0" };

    function stubOlder() {
      return stubFetch((path) => {
        if (path !== "/app/update") {
          return new Response(JSON.stringify({ state: "waiting", message: "" }));
        }
        return new Response(JSON.stringify({ detail: OLDER }), { status: 409 });
      });
    }

    it("asks for a confirmation that explains the risks, and sends nothing more if cancelled", async () => {
      const calls = stubOlder();
      render(<UpdatePanel onLogout={vi.fn()} />);

      await pickFiles();
      await userEvent.click(screen.getByRole("button", { name: "Installa l'aggiornamento" }));

      const dialog = await screen.findByRole("dialog", { name: "Tornare alla versione 1.0.0?" });
      expect(dialog).toHaveTextContent("non si avvierà");
      expect(dialog).toHaveTextContent("perdendo quanto inserito dopo");
      expect(dialog).toHaveTextContent("registro degli aggiornamenti");
      await userEvent.click(screen.getByRole("button", { name: "Annulla" }));

      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
      expect(calls.filter((call) => call.path === "/app/update").map((call) => call.allowDowngrade)).toEqual(["false"]);
      expect(screen.getByRole("button", { name: "Installa l'aggiornamento" })).toBeEnabled();
    });

    it("sends the update again with the confirmation", async () => {
      const calls = stubOlder();
      render(<UpdatePanel onLogout={vi.fn()} />);

      await pickFiles();
      await userEvent.click(screen.getByRole("button", { name: "Installa l'aggiornamento" }));
      await userEvent.click(await screen.findByRole("button", { name: "Installa comunque la versione 1.0.0" }));

      await vi.waitFor(() =>
        expect(calls.filter((call) => call.path === "/app/update").map((call) => call.allowDowngrade)).toEqual(["false", "true"]),
      );
    });
  });
});
