import assert from "node:assert/strict";
import test from "node:test";
import { CLUSTER_DISTANCE, clusterByDistance, clusterKind, matchingGroup, placesLabel } from "./mapClusters.js";

test("points farther apart than the marker stay separate", () => {
  const groups = clusterByDistance(
    [
      { x: 0, y: 0, item: { id: 1 } },
      { x: CLUSTER_DISTANCE + 1, y: 0, item: { id: 2 } },
    ],
    CLUSTER_DISTANCE,
  );
  assert.equal(groups.length, 2);
  assert.deepEqual(
    groups.map((group) => group.items.map((item) => item.id)).sort(),
    [[1], [2]],
  );
});

test("overlapping points become one group at their midpoint", () => {
  const groups = clusterByDistance(
    [
      { x: 0, y: 0, item: { id: 1 } },
      { x: 20, y: 0, item: { id: 2 } },
    ],
    CLUSTER_DISTANCE,
  );
  assert.equal(groups.length, 1);
  assert.deepEqual(
    groups[0].items.map((item) => item.id),
    [1, 2],
  );
  assert.equal(groups[0].x, 10);
  assert.equal(groups[0].y, 0);
});

test("a chain of overlapping points stays one group", () => {
  const groups = clusterByDistance(
    [
      { x: 0, y: 0, item: { id: 1 } },
      { x: 30, y: 0, item: { id: 2 } },
      { x: 60, y: 0, item: { id: 3 } },
    ],
    CLUSTER_DISTANCE,
  );
  assert.equal(groups.length, 1);
  assert.equal(groups[0].items.length, 3);
});

test("the same coordinates stay together and a distant point stays alone", () => {
  const groups = clusterByDistance(
    [
      { x: 5, y: 5, item: { id: 1 } },
      { x: 5, y: 5, item: { id: 2 } },
      { x: 400, y: 5, item: { id: 3 } },
    ],
    CLUSTER_DISTANCE,
  );
  const sizes = groups.map((group) => group.items.length).sort();
  assert.deepEqual(sizes, [1, 2]);
});

test("zooming in separates places that only overlap on the city view", () => {
  const places = [
    { id: 1, lat: 55.75, lon: 37.61 },
    { id: 2, lat: 55.751, lon: 37.612 },
  ];
  const project = (zoom) => (lat, lon) => ({ x: lon * 2 ** zoom, y: lat * 2 ** zoom });
  const at = (zoom) =>
    clusterByDistance(
      places.map((place) => ({ ...project(zoom)(place.lat, place.lon), item: place })),
      CLUSTER_DISTANCE,
    );
  assert.equal(at(8).length, 1);
  assert.equal(at(16).length, 2);
});

test("a group is mixed only when your posts and other posts overlap", () => {
  assert.equal(clusterKind([{ is_own: true }, { is_own: false }]), "mixed");
  assert.equal(clusterKind([{ is_own: true }, { is_own: true }]), "own");
  assert.equal(clusterKind([{ is_own: false }]), "other");
});

test("an open group closes once those posts are no longer one cluster", () => {
  const first = { id: 1 };
  const second = { id: 2 };
  const together = matchingGroup([first, second], [{ items: [first, second] }]);
  assert.deepEqual(
    together.items.map((item) => item.id),
    [1, 2],
  );
  assert.equal(matchingGroup([first, second], [{ items: [first] }, { items: [second] }]), null);
});

test("the marker count is spoken in Russian", () => {
  assert.equal(placesLabel(1), "1 место");
  assert.equal(placesLabel(2), "2 места");
  assert.equal(placesLabel(5), "5 мест");
  assert.equal(placesLabel(11), "11 мест");
  assert.equal(placesLabel(21), "21 место");
});
