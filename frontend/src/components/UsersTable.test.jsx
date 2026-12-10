import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import UsersTable from "./UsersTable.jsx";

describe("UsersTable", () => {
  it("never offers to deactivate the logged-in expert", () => {
    render(
      <UsersTable
        users={[
          { id: 1, username: "expert_demo", role: "expert", is_active: true },
          { id: 2, username: "operator_demo", role: "operator", is_active: false },
        ]}
        currentUserId={1}
        onToggleActive={vi.fn()}
        onResetPassword={vi.fn()}
      />,
    );

    expect(screen.queryByRole("button", { name: "Disattiva" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Riattiva" })).toBeInTheDocument();
    expect(screen.getByText("disattivato")).toBeInTheDocument();
  });
});
