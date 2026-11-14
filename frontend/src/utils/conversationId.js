// Identifier of a chat conversation, sent with every turn so the backend can log it.
//
// crypto.randomUUID() exists only in "secure contexts" (https or localhost): a server
// reached at http://192.168.x.x on the factory LAN is not one. getRandomValues() is
// available everywhere, so the UUID (version 4) is built from it.

/** Returns a new random UUID v4, e.g. "3b241101-e2bb-4255-8caf-4136c566a962". */
export function newConversationId() {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 0x0f) | 0x40; // version 4
  bytes[8] = (bytes[8] & 0x3f) | 0x80; // RFC 4122 variant
  const hex = Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}
