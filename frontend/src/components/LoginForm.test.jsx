import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import LoginForm from "./LoginForm.jsx";

describe("LoginForm", () => {
  it("passes username and password to onSubmit", async () => {
    const onSubmit = vi.fn();
    render(<LoginForm onSubmit={onSubmit} error={null} loading={false} />);

    await userEvent.type(screen.getByLabelText("Username"), "expert_demo");
    await userEvent.type(screen.getByLabelText("Password"), "expert123");
    await userEvent.click(screen.getByRole("button", { name: "Accedi" }));

    expect(onSubmit).toHaveBeenCalledWith("expert_demo", "expert123");
  });

  it("shows the error and disables the button while loading", () => {
    render(<LoginForm onSubmit={vi.fn()} error="Credenziali non valide" loading />);

    expect(screen.getByRole("alert")).toHaveTextContent("Credenziali non valide");
    expect(screen.getByRole("button", { name: "Accesso in corso..." })).toBeDisabled();
  });
});
