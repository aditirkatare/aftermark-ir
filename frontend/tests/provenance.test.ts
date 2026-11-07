import { it, expect } from "vitest";
import { verified } from "../src/types/contracts";
import { fixtureAnalysis } from "../src/api/simulation";
it("synthetic and legacy verification metadata are not independent authentication", () => {
  const hit = fixtureAnalysis("INC-103", "memory_on").memory_hits[0];
  expect(verified(hit)).toBe(false);
  expect(verified({ ...hit, source_kind: "hindsight_memory", trust: "verified",
    actor: "claimed operator", verified_at: "claimed date", ledger_ref: "claimed ledger" })).toBe(false);
});
