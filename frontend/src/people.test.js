import assert from "node:assert/strict";
import test from "node:test";
import { filterPeople, friendStatus, mutualLabel, personTitle } from "./people.js";

const nina = { display_name: "Нина", surname: "Орлова", username: "nina", relation: "friend", is_close: true };
const gleb = { display_name: "Глеб", surname: "", username: "gleb_m", relation: "none" };

test("a person is titled by name and surname when there is one", () => {
  assert.equal(personTitle(nina), "Нина Орлова");
  assert.equal(personTitle(gleb), "Глеб");
});

test("a close friend is marked as close, other relations get their own text", () => {
  assert.equal(friendStatus(nina), "Близкий друг");
  assert.equal(friendStatus(gleb), "Не в друзьях");
  assert.equal(friendStatus({ relation: "unknown" }), "");
});

test("mutual friends are counted in words", () => {
  assert.equal(mutualLabel(0), "Нет общих");
  assert.equal(mutualLabel(1), "1 общий");
  assert.equal(mutualLabel(4), "4 общих");
});

test("the friend list filters by name, surname or username, with or without @", () => {
  assert.deepEqual(filterPeople([nina, gleb], "  "), [nina, gleb]);
  assert.deepEqual(filterPeople([nina, gleb], "орл"), [nina]);
  assert.deepEqual(filterPeople([nina, gleb], "@GLEB"), [gleb]);
  assert.deepEqual(filterPeople([nina, gleb], "глеб"), [gleb]);
  assert.deepEqual(filterPeople([nina, gleb], "петя"), []);
});
