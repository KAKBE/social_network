const RELATION_TEXT = {
  self: "Это вы",
  friend: "Друг",
  outgoing: "Заявка отправлена",
  incoming: "Хочет добавить вас",
  none: "Не в друзьях",
};

export function personTitle(person) {
  return [person.display_name, person.surname].filter(Boolean).join(" ");
}

export function personLetter(person) {
  return person.display_name.trim().charAt(0).toUpperCase();
}

export function friendStatus(person) {
  if (person.relation === "friend" && person.is_close) return "Близкий друг";
  return RELATION_TEXT[person.relation] ?? "";
}

export function mutualLabel(count) {
  if (count === 1) return "1 общий";
  if (count === 0) return "Нет общих";
  return `${count} общих`;
}

export function filterPeople(people, query) {
  const term = query.trim().toLocaleLowerCase("ru-RU");
  if (!term) return people;
  const bare = term.startsWith("@") ? term.slice(1) : term;
  return people.filter((person) => {
    const name = personTitle(person).toLocaleLowerCase("ru-RU");
    const username = person.username.toLocaleLowerCase("ru-RU");
    return name.includes(term) || username.includes(bare);
  });
}
