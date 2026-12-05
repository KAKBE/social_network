import assert from "node:assert/strict";
import test from "node:test";
import { savedRecommendationCandidates } from "./savedRecommendation.js";

test("saved places match by ID even when several places share coordinates", () => {
  const saved = { id: 8, lat: 55, lon: 37 };
  const expected = { id: 10, place: saved, status: "published" };
  const other = { id: 11, place: { ...saved, id: 9 }, status: "published" };
  const draft = { id: 12, place: saved, status: "draft" };
  assert.deepEqual(savedRecommendationCandidates(saved, [other, expected, draft]), [expected]);
  assert.deepEqual(savedRecommendationCandidates({ ...saved, limited: true }, [expected]), []);
});
