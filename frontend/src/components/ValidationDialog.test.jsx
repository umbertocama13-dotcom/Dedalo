import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import ValidationDialog from "./ValidationDialog.jsx";

describe("ValidationDialog", () => {
  it("reports the choice of the expert", async () => {
    const onChoose = vi.fn();
    render(<ValidationDialog onChoose={onChoose} onCancel={vi.fn()} />);

    await userEvent.click(screen.getByRole("button", { name: "Lascia in revisione" }));
    await userEvent.click(screen.getByRole("button", { name: "Convalida subito" }));

    expect(onChoose.mock.calls).toEqual([["draft"], ["validated"]]);
  });

  it("can be cancelled without saving", async () => {
    const onCancel = vi.fn();
    render(<ValidationDialog onChoose={vi.fn()} onCancel={onCancel} />);

    await userEvent.click(screen.getByRole("button", { name: "Annulla" }));

    expect(onCancel).toHaveBeenCalledTimes(1);
  });
});
