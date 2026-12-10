import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import ChatInput from "./ChatInput.jsx";

function renderInput(props = {}) {
  const onSend = vi.fn();
  render(<ChatInput onSend={onSend} disabled={false} placeholder="Descrivi il sintomo" {...props} />);
  return { onSend, box: screen.getByPlaceholderText("Descrivi il sintomo") };
}

describe("ChatInput", () => {
  it("sends the trimmed text with Enter and empties the box", async () => {
    const { onSend, box } = renderInput();

    await userEvent.type(box, "  la pinza non chiude  {Enter}");

    expect(onSend).toHaveBeenCalledWith("la pinza non chiude");
    expect(box).toHaveValue("");
  });

  it("inserts a new line with Shift+Enter instead of sending", async () => {
    const { onSend, box } = renderInput();

    await userEvent.type(box, "riga uno{Shift>}{Enter}{/Shift}riga due");

    expect(onSend).not.toHaveBeenCalled();
    expect(box).toHaveValue("riga uno\nriga due");
  });

  it("never sends blank text or while disabled", async () => {
    const { onSend, box } = renderInput();
    await userEvent.type(box, "   {Enter}");
    expect(screen.getByRole("button", { name: "Invia" })).toBeDisabled();

    renderInput({ disabled: true, placeholder: "Bloccato" });
    expect(screen.getByPlaceholderText("Bloccato")).toBeDisabled();
    expect(onSend).not.toHaveBeenCalled();
  });
});
