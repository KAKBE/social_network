<script setup>
import { nextTick, ref, watch } from "vue";
import Icon from "./Icon.vue";

const props = defineProps({
  lists: { type: Array, required: true },
  pending: { type: Object, default: null },
  postChoices: { type: Object, default: null },
  focusedId: { type: [Number, String], default: null },
  active: { type: Boolean, default: false },
});
const emit = defineEmits(["create", "rename", "delete", "remove", "show-on-map", "open-place", "open-post", "add"]);
const title = ref("");
const creating = ref(false);
const root = ref(null);
const titleInput = ref(null);
const selectedId = ref(null);
const editingId = ref(null);
const draftTitle = ref("");

watch(
  () => props.pending?.id ?? null,
  () => {
    selectedId.value = null;
  },
);

watch(
  () => props.lists,
  (rows) => {
    if (selectedId.value != null && !rows.some((row) => row.id === selectedId.value)) {
      selectedId.value = null;
    }
    if (editingId.value == null) return;
    const current = rows.find((row) => row.id === editingId.value);
    if (current == null || current.title === draftTitle.value.trim()) editingId.value = null;
  },
);

watch(() => [props.active, props.focusedId], async ([active, id]) => {
  if (!active || id == null) return;
  await nextTick();
  root.value?.querySelector(`#collection-${id}`)?.scrollIntoView({ block: "nearest" });
});

async function startCreate() {
  creating.value = true;
  await nextTick();
  titleInput.value?.focus();
}

function create() {
  const value = title.value.trim();
  if (!value) return;
  emit("create", value);
  title.value = "";
  creating.value = false;
}

function startRename(list) {
  editingId.value = list.id;
  draftTitle.value = list.title;
}

function saveRename(list) {
  const value = draftTitle.value.trim();
  if (!value || value === list.title) {
    editingId.value = null;
    return;
  }
  emit("rename", list.id, value);
}

function removeList(list) {
  if (!window.confirm(`Удалить «${list.title}»? Места из избранного пропадут.`)) return;
  emit("delete", list.id);
}
</script>

<template>
  <section ref="root" class="page lists-page" :class="{ 'list-picker': pending }">
    <h1>{{ pending ? "В избранное" : "Избранное" }}</h1>
    <p class="page-intro">{{ pending ? pending.name : "Ваши подборки и сохранённые места" }}</p>
    <p v-if="pending" class="pending-place" :class="{ chosen: selectedId }">
      {{ selectedId ? "Выбрана подборка" : "Выберите подборку" }}
    </p>
    <p v-if="pending && !lists.length" class="muted">Избранного нет. Создайте подборку, выберите её и нажмите «Добавить».</p>
    <button v-if="pending && selectedId" class="primary add-place" @click="emit('add', selectedId)">Добавить</button>
    <p v-if="!lists.length && !pending" class="muted">Подборок пока нет. Создайте первую и сохраняйте туда места.</p>
    <article
      v-for="l in lists"
      :key="l.id"
      :id="`collection-${l.id}`"
      class="card collection"
      :class="{ chosen: pending && selectedId === l.id, 'collection-focused': !pending && focusedId === l.id }"
    >
      <div class="list-head">
        <h3 v-if="editingId !== l.id">
          <button v-if="pending" class="link title" type="button" :aria-pressed="selectedId === l.id" @click="selectedId = l.id">
            <Icon name="bookmark" />{{ l.title }}
          </button>
          <template v-else><span class="collection-symbol"><Icon :name="l.places[0]?.category === 'food' ? 'cup' : 'bookmark'" /></span>{{ l.title }}</template>
        </h3>
        <form v-else class="search rename" @submit.prevent="saveRename(l)">
          <input v-model="draftTitle" maxlength="100" :aria-label="`Название «${l.title}»`" />
          <button type="submit">Сохранить</button>
          <button type="button" class="link" @click="editingId = null">Отмена</button>
        </form>
        <div v-if="!pending && editingId !== l.id" class="card-tools">
          <span class="count-pill">{{ l.places.length }}</span>
          <button type="button" class="icon" aria-label="Переименовать" @click="startRename(l)">
            <Icon name="pencil" />
          </button>
          <button type="button" class="icon danger-icon" aria-label="Удалить" @click="removeList(l)">
            <Icon name="trash" />
          </button>
        </div>
      </div>
      <p v-if="!pending && !l.places.length" class="muted">Пока пусто. Сохраните место из ленты или с карты.</p>
      <ul v-else-if="!pending" class="list-places">
        <li v-for="p in l.places" :key="p.item_id">
          <div class="saved-place-row">
            <button v-if="!p.limited" class="place-row" type="button" @click="emit('open-place', p)">
              <Icon name="feed" />
              <span><strong>{{ p.name }}</strong></span>
            </button>
            <div v-else class="place-row">
              <span>
                <strong>{{ p.name }}</strong>
                <span class="muted">Рекомендация недоступна</span>
                <span v-if="p.address" class="muted">{{ p.address }}</span>
              </span>
            </div>
            <button class="icon" type="button" :aria-label="`На карте: ${p.name}`" @click="emit('show-on-map', p)">
              <Icon name="pin" />
            </button>
            <button class="icon" type="button" aria-label="Убрать из избранного" @click="emit('remove', l.id, p.item_id)">
              <Icon name="x" />
            </button>
          </div>
          <div v-if="postChoices?.itemId === p.item_id" class="saved-post-choices">
            <p class="muted">Выберите рекомендацию об этом месте</p>
            <button v-for="post in postChoices.items" :key="post.id" class="link" type="button" @click="emit('open-post', post)">
              {{ post.author.display_name }} · {{ new Date(post.created_at).toLocaleDateString("ru-RU") }}
              <small>{{ post.text }}</small>
            </button>
          </div>
        </li>
      </ul>
    </article>
    <form v-if="creating" class="search create-collection" @submit.prevent="create">
      <input ref="titleInput" v-model="title" maxlength="100" placeholder="Новая подборка, например «Свидания»" aria-label="Новая подборка" />
      <button :class="{ primary: !pending }">Создать</button>
    </form>
    <button v-else type="button" :class="{ primary: !pending }" @click="startCreate"><Icon name="add" />Новая подборка</button>
  </section>
</template>
