import { describe, expect, it } from "vitest";

import { newConversationId } from "./conversationId.js";

describe("newConversationId", () => {
  it("returns a version 4 UUID, different every time", () => {
    const first = newConversationId();

    expect(first).toMatch(/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
    expect(newConversationId()).not.toBe(first);
  });
});
