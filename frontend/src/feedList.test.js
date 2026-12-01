import assert from "node:assert/strict";
import test from "node:test";
import {
  feedEmpty,
  filterRecommendations,
  filterSummary,
  peopleDirectory,
  personMatches,
  resolvePerson,
} from "./feedList.js";

function post(id, { own = false, city = "Москва", author = "anya", name = "Аня" } = {}) {
  return { id, is_own: own, place: { city }, author: { username: author, display_name: name } };
}

const people = peopleDirectory(
  [
    { username: "anya", display_name: "Аня Соколова", is_close: true },
    { username: "sasha", display_name: "Саша", is_close: false },
    { username: "anna", display_name: "Анна", is_close: false },
  ],
  { username: "lesha", display_name: "Лёша Волков" },
);

test("new posts stay until they are opened, then leave the new list and stay in the full one", () => {
  const items = [post(1), post(2, { author: "sasha" }), post(3, { own: true, author: "lesha" })];
  assert.deepEqual(filterRecommendations(items, { seen: [] }).map((item) => item.id), [1, 2]);
  assert.deepEqual(filterRecommendations(items, { seen: [1] }).map((item) => item.id), [2]);
  assert.deepEqual(
    filterRecommendations(items, { scope: "all", seen: [1] }).map((item) => item.id),
    [1, 2],
  );
});

test("the map circle keeps own posts, friends and close friends do not", () => {
  const items = [
    post(1, { author: "anya" }),
    post(2, { author: "sasha" }),
    post(3, { own: true, author: "lesha" }),
  ];
  const closeUsernames = ["anya"];
  assert.deepEqual(
    filterRecommendations(items, { scope: "all", circle: "map" }).map((item) => item.id),
    [1, 2, 3],
  );
  assert.deepEqual(
    filterRecommendations(items, { scope: "all", circle: "friends" }).map((item) => item.id),
    [1, 2],
  );
  assert.deepEqual(
    filterRecommendations(items, { scope: "all", circle: "close", closeUsernames }).map((item) => item.id),
    [1],
  );
  assert.deepEqual(filterRecommendations(items, { scope: "new", circle: "map", seen: [] }).map((item) => item.id), [
    1, 2,
  ]);
});

test("a person can be limited to posts that are still new", () => {
  const items = [post(1, { author: "anya" }), post(2, { author: "anya" }), post(3, { author: "sasha" })];
  assert.deepEqual(
    filterRecommendations(items, { person: "anya", scope: "new", seen: [1] }).map((item) => item.id),
    [2],
  );
  assert.deepEqual(
    filterRecommendations(items, { person: "anya", scope: "all", seen: [1] }).map((item) => item.id),
    [1, 2],
  );
  assert.deepEqual(filterRecommendations(items, { person: "lesha", scope: "all" }), []);
});

test("city stays an exact match", () => {
  const items = [post(1, { city: "Москва" }), post(2, { city: "" }), post(3, { city: "Москва", author: "sasha" })];
  assert.deepEqual(filterRecommendations(items, { city: "Москва" }).map((item) => item.id), [1, 3]);
  assert.deepEqual(filterRecommendations(items, { city: "Моск" }), []);
});

test("the add sentence is only for a friend list that is actually empty", () => {
  assert.equal(feedEmpty([post(1, { own: true })], { scope: "new", circle: "friends" }), "add");
  assert.equal(feedEmpty([], { scope: "all", circle: "map" }), "add");
  assert.equal(feedEmpty([post(1)], { scope: "new", circle: "friends", seen: [1] }), "seen");
  assert.equal(feedEmpty([post(1, { city: "Москва" })], { scope: "all", circle: "friends", city: "Казань" }), "city");
  assert.equal(feedEmpty([post(1)], { scope: "all", circle: "close", closeUsernames: [] }), "no-close");
  assert.equal(feedEmpty([post(1, { author: "sasha" })], { scope: "all", circle: "close", closeUsernames: ["anya"] }), "close");
  assert.equal(feedEmpty([post(1)], { scope: "all", person: "sasha" }), "person");
  assert.equal(feedEmpty([post(1)], { scope: "all", circle: "friends" }), "posts");
});

test("name and username search finds one person or asks to choose", () => {
  assert.equal(resolvePerson(people, "anya").person.displayName, "Аня Соколова");
  assert.equal(resolvePerson(people, "@Леша").status, "none");
  assert.equal(resolvePerson(people, "lesha").person.self, true);
  assert.equal(resolvePerson(people, "Аня Соколова").person.username, "anya");
  assert.equal(resolvePerson(people, "ан").status, "many");
  assert.deepEqual(
    personMatches(people, "ан").map((person) => person.username),
    ["anna", "anya"],
  );
  assert.equal(resolvePerson(people, "").status, "empty");
});

test("the summary names the active filter", () => {
  assert.equal(filterSummary(12, { scope: "new", circle: "friends" }), "12 новых от друзей");
  assert.equal(filterSummary(3, { scope: "all", circle: "close" }), "3 от близких");
  assert.equal(filterSummary(180, { scope: "all", circle: "map", city: "Москва" }), "180 на карте · Москва");
  assert.equal(filterSummary(2, { scope: "new", circle: "friends", personName: "Аня Соколова" }), "2 новых · Аня Соколова");
});
