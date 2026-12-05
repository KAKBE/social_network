<script setup>
import { computed, onBeforeUnmount, ref, watch } from "vue";
import Icon from "./Icon.vue";
import { personMatches, resolvePerson } from "../feedList.js";

const props = defineProps({
  active: { type: Boolean, default: true },
  mode: { type: String, default: "map" },
  category: { type: String, default: "" },
  scope: { type: String, required: true },
  circle: { type: String, required: true },
  person: { type: String, default: "" },
  city: { type: String, default: "" },
  people: { type: Array, required: true },
  summary: { type: String, required: true },
  empty: { type: String, required: true },
});
const emit = defineEmits(["change", "add", "opened", "category"]);

const open = ref(false);
const query = ref("");
const cityDraft = ref(props.city);
const hint = ref("");
const sheet = ref(null);

watch(
  () => props.city,
  (value) => {
    cityDraft.value = value;
  },
);

const chosen = computed(() => props.people.find((person) => person.username === props.person) ?? null);
const suggestions = computed(() => (query.value.trim() ? personMatches(props.people, query.value) : []));
const custom = computed(
  () => props.scope !== "new" || props.circle !== "friends" || Boolean(props.person) || Boolean(props.city.trim()),
);

function change(patch) {
  emit("change", patch);
}

function reset() {
  query.value = "";
  cityDraft.value = "";
  hint.value = "";
  change({ scope: "new", circle: "friends", person: "", city: "" });
}

function commit() {
  const city = cityDraft.value.trim();
  const found = resolvePerson(props.people, query.value);
  if (!query.value.trim()) {
    hint.value = "";
    change({ city });
    open.value = false;
    return;
  }
  if (found.status === "one") {
    hint.value = "";
    query.value = "";
    change({ city, person: found.person.username });
    open.value = false;
    return;
  }
  change({ city });
  hint.value = found.status === "many" ? "Выберите человека из списка" : "Никого с таким именем нет";
}

function dismiss() {
  query.value = "";
  hint.value = "";
  change({ city: cityDraft.value.trim() });
  open.value = false;
}

function choose(person) {
  query.value = "";
  hint.value = "";
  change({ person: person.username, city: cityDraft.value.trim() });
}

function show() {
  open.value = true;
  emit("opened");
}

function onKey(event) {
  if (event.key === "Escape") dismiss();
}

watch(() => props.active, (value) => {
  if (!value) open.value = false;
});

watch(open, (value) => {
  if (!value) return;
  document.addEventListener("keydown", onKey);
  requestAnimationFrame(() => sheet.value?.querySelector("input")?.focus());
});

watch(open, (value, previous) => {
  if (previous && !value) document.removeEventListener("keydown", onKey);
});

onBeforeUnmount(() => document.removeEventListener("keydown", onKey));
</script>

<template>
  <div class="filter-dock">
    <div class="filter-actions">
      <template v-if="mode === 'map'">
        <button v-for="chip in [{ id: '', label: 'Все места' }, { id: 'food', label: 'Еда и кофе' }, { id: 'walk', label: 'Прогулки' }]"
          :key="chip.id" type="button" class="filter-choice" :class="{ active: category === chip.id }"
          :aria-pressed="category === chip.id" @click="emit('category', chip.id)"
        >{{ chip.label }}</button>
      </template>
      <template v-else>
        <button class="filter-choice" type="button" @click="show"><Icon name="pin" />{{ city || "Все города" }}</button>
        <button class="filter-choice" type="button" @click="show"><Icon name="filter" />{{ chosen?.displayName || "Все авторы" }}</button>
      </template>
      <button v-if="mode === 'map'" type="button" class="filter-launch" :class="{ custom }" aria-label="Фильтры" @click="show"><Icon name="filter" /></button>
    </div>
    <div v-if="!open && (custom || empty !== 'posts')" class="filter-status">
      <button v-if="custom" type="button" class="filter-pill" @click="reset">
        <span>{{ summary }}</span>
        <Icon name="x" />
      </button>
      <button v-if="empty === 'add'" type="button" class="link empty-feed" @click="emit('add')">
        Рекомендаций нет, но вы можете добавить свою
      </button>
      <p v-else-if="empty === 'seen'" class="filter-note">
        <span>Непросмотренных нет</span>
        <button type="button" class="chip" @click="change({ scope: 'all' })">Показать все</button>
      </p>
      <p v-else-if="empty === 'person'" class="filter-pill quiet">Таких постов нет</p>
      <p v-else-if="empty === 'no-close'" class="filter-pill quiet">Близких друзей пока нет</p>
      <p v-else-if="empty === 'close'" class="filter-pill quiet">У близких друзей нет рекомендаций</p>
      <p v-else-if="empty === 'city'" class="filter-pill quiet">В этом городе рекомендаций нет</p>
      <p v-else-if="empty === 'none'" class="filter-pill quiet">Ничего не нашлось</p>
    </div>

    <Teleport to="body">
      <Transition name="filter-sheet">
      <div v-if="open" class="filter-sheet-layer">
        <button class="filter-sheet-backdrop" type="button" aria-label="Закрыть фильтры" @click="dismiss"></button>
        <section ref="sheet" class="filter-sheet" role="dialog" aria-modal="true" aria-label="Фильтры" tabindex="-1">
          <div class="filter-sheet-head">
            <h2>Фильтры</h2>
            <button type="button" class="link" @click="commit">Готово</button>
          </div>
          <div class="segment" role="group" aria-label="Какие посты">
            <button type="button" :class="{ active: scope === 'new' }" @click="change({ scope: 'new' })">Новые</button>
            <button type="button" :class="{ active: scope === 'all' }" @click="change({ scope: 'all' })">Все</button>
          </div>
          <div class="chips" role="group" aria-label="Чьи посты">
            <button
              type="button"
              class="chip"
              :class="{ active: !person && circle === 'friends' }"
              @click="change({ circle: 'friends', person: '' })"
            >
              Друзья
            </button>
            <button
              type="button"
              class="chip"
              :class="{ active: !person && circle === 'close' }"
              @click="change({ circle: 'close', person: '' })"
            >
              Близкие
            </button>
            <button
              type="button"
              class="chip"
              :class="{ active: !person && circle === 'map' }"
              @click="change({ circle: 'map', person: '' })"
            >
              На карте
            </button>
            <button
              v-if="chosen"
              type="button"
              class="chip active"
              :aria-label="`Убрать ${chosen.displayName}`"
              @click="change({ person: '' })"
            >
              {{ chosen.displayName }}
            </button>
          </div>
          <form class="stack" @submit.prevent="commit">
            <input
              v-model="query"
              aria-label="Имя или username"
              placeholder="Имя или username"
              autocomplete="off"
              maxlength="80"
            />
            <ul v-if="suggestions.length" class="person-suggest" role="listbox">
              <li v-for="item in suggestions" :key="item.username">
                <button type="button" role="option" @click="choose(item)">
                  <span>{{ item.displayName }}</span>
                  <span class="muted">@{{ item.username }}</span>
                </button>
              </li>
            </ul>
            <p v-if="hint" class="muted small">{{ hint }}</p>
            <input v-model="cityDraft" aria-label="Город" placeholder="Город" maxlength="120" />
          </form>
          <p class="muted small filter-summary">{{ summary }}</p>
        </section>
      </div>
      </Transition>
    </Teleport>
  </div>
</template>
