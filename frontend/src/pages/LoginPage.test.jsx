import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import LoginPage from "./LoginPage.jsx";

function stubFetch(...responses) {
  const fetchMock = vi.fn();
  responses.forEach((response) => fetchMock.mockResolvedValueOnce(response));
  vi.stubGlobal("fetch", fetchMock);
}

async function submit(username, password) {
  await userEvent.type(screen.getByLabelText("Username"), username);
  await userEvent.type(screen.getByLabelText("Password"), password);
  await userEvent.click(screen.getByRole("button", { name: "Accedi" }));
}

describe("LoginPage", () => {
  it("adds the warning to the error after several failed attempts", async () => {
    stubFetch(
      new Response(JSON.stringify({ detail: "Incorrect username or password" }), {
        status: 400,
        headers: { "X-Failed-Login-Attempts": "5" },
      }),
    );
    render(<LoginPage onLogin={vi.fn()} />);

    await submit("operator_demo", "sbagliata");

    expect(await screen.findByRole("alert")).toHaveTextContent("sono stati effettuati 5 tentativi di accesso non riusciti");
  });

  it("passes the number of previous failures to the app after a successful login", async () => {
    stubFetch(
      new Response(JSON.stringify({ access_token: "t", token_type: "bearer", failed_attempts_warning: 6 })),
      new Response(JSON.stringify({ id: 2, username: "operator_demo", role: "operator", is_active: true })),
    );
    const onLogin = vi.fn();
    render(<LoginPage onLogin={onLogin} />);

    await submit("operator_demo", "operator123");

    await vi.waitFor(() => expect(onLogin).toHaveBeenCalledWith(expect.objectContaining({ id: 2 }), 6));
  });
});
