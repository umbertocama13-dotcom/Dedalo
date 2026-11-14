import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import PasswordForm from "./PasswordForm.jsx";

describe("PasswordForm", () => {
  it("refuses two different new passwords without calling onSubmit", async () => {
    const onSubmit = vi.fn();
    render(<PasswordForm askCurrent title="Cambia" saving={false} error={null} onSubmit={onSubmit} />);

    await userEvent.type(screen.getByLabelText("Password attuale"), "vecchia-pass");
    await userEvent.type(screen.getByLabelText(/Nuova password/), "nuova-password");
    await userEvent.type(screen.getByLabelText("Ripeti la nuova password"), "nuova-passwor");
    await userEvent.click(screen.getByRole("button", { name: "Salva password" }));

    expect(screen.getByRole("alert")).toHaveTextContent("non coincidono");
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it("sends only the new password when the current one is not asked", async () => {
    const onSubmit = vi.fn();
    render(<PasswordForm askCurrent={false} title="Reset" saving={false} error={null} onSubmit={onSubmit} />);

    await userEvent.type(screen.getByLabelText(/Nuova password/), "nuova-password");
    await userEvent.type(screen.getByLabelText("Ripeti la nuova password"), "nuova-password");
    await userEvent.click(screen.getByRole("button", { name: "Salva password" }));

    expect(onSubmit).toHaveBeenCalledWith({ newPassword: "nuova-password" });
  });
});
