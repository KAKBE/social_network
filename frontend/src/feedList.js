export function peopleDirectory(friends, self) {
  const people = friends.map((friend) => ({
    username: friend.username,
    displayName: friend.display_name,
    close: Boolean(friend.is_close),
    self: false,
  }));
  if (self?.username) {
    people.push({
      username: self.username,
      displayName: self.display_name || self.username,
      close: false,
      self: true,
    });
  }
  return people;
}

function fold(value) {
  return value.trim().toLocaleLowerCase("ru-RU");
}

export function personMatches(people, query) {
  const term = fold(query);
  if (!term) return [];
  const bare = term.startsWith("@") ? term.slice(1) : term;
  return people
    .filter((person) => {
      const username = person.username.toLocaleLowerCase("ru-RU");
      const name = person.displayName.toLocaleLowerCase("ru-RU");
      return username.includes(bare) || name.includes(term);
    })
    .sort((left, right) => {
      const leftExact = left.username.toLocaleLowerCase("ru-RU") === bare ? 0 : 1;
      const rightExact = right.username.toLocaleLowerCase("ru-RU") === bare ? 0 : 1;
      return leftExact - rightExact || left.displayName.localeCompare(right.displayName, "ru");
    })
    .slice(0, 6);
}

export function resolvePerson(people, query) {
  const term = fold(query);
  if (!term) return { status: "empty" };
  const bare = term.startsWith("@") ? term.slice(1) : term;
  const exact = people.find((person) => person.username.toLocaleLowerCase("ru-RU") === bare);
  if (exact) return { status: "one", person: exact };
  const named = people.filter((person) => person.displayName.toLocaleLowerCase("ru-RU") === term);
  if (named.length === 1) return { status: "one", person: named[0] };
  const matches = personMatches(people, query);
  if (matches.length === 1) return { status: "one", person: matches[0] };
  if (matches.length > 1) return { status: "many" };
  return { status: "none" };
}

export function filterRecommendations(
  items,
  { scope = "new", circle = "friends", person = "", city = "", seen = [], closeUsernames = [] } = {},
) {
  const placeCity = city.trim();
  const seenIds = seen instanceof Set ? seen : new Set(seen);
  const close = new Set(closeUsernames);
  return items.filter((item) => {
    if (person) {
      if (item.author?.username !== person) return false;
    } else if (circle === "close") {
      if (!close.has(item.author?.username)) return false;
    } else if (circle === "friends") {
      if (item.is_own) return false;
    }
    if (placeCity && (item.place?.city ?? "") !== placeCity) return false;
    if (scope === "new" && (item.is_own || seenIds.has(item.id))) return false;
    return true;
  });
}

export function feedEmpty(items, options) {
  const filtered = filterRecommendations(items, options);
  if (filtered.length) return "posts";
  if (options.scope === "new") {
    const opened = filterRecommendations(items, { ...options, scope: "all" });
    if (opened.length) return "seen";
  }
  if (options.person) return "person";
  if (options.circle === "close") return options.closeUsernames?.length ? "close" : "no-close";
  if ((options.city || "").trim()) return "city";
  if (options.circle === "map" && items.length) return "none";
  return "add";
}

export function filterSummary(count, { scope, circle, personName = "", city = "" }) {
  const fresh = scope === "new" ? "новых" : "";
  let who = "от друзей";
  if (personName) who = `· ${personName}`;
  else if (circle === "close") who = "от близких";
  else if (circle === "map") who = "на карте";
  const parts = [String(count), fresh, who].filter(Boolean);
  const place = city.trim();
  return place ? `${parts.join(" ")} · ${place}` : parts.join(" ");
}
