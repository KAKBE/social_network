<script setup>
import { ref, watch } from "vue";
import { categoryLabel } from "../categories.js";

const props = defineProps({
  chip: { type: String, required: true },
  posts: { type: Array, required: true },
  custom: { type: Boolean, default: false },
  hidden: { type: Boolean, default: false },
  draftCount: { type: Number, default: 0 },
  busy: { type: Boolean, default: false },
});
const visibility = defineModel("visibility", { type: String, required: true });
const emit = defineEmits(["rename", "remove", "run"]);

const renaming = ref(false);
const draft = ref("");

watch(
  () => props.chip,
  () => {
    renaming.value = false;
  },
);

function startRename() {
  renaming.value = true;
  draft.value = props.chip;
}

function submitRename() {
  const title = draft.value.trim();
  if (!title || title === props.chip) {
    renaming.value = false;
    return;
  }
  emit("rename", title);
}
</script>

<template>
  <section class="category-tools">
    <div class="list-head">
      <h3 v-if="!renaming">{{ categoryLabel(chip) }}</h3>
      <form v-else class="search rename" @submit.prevent="submitRename">
        <input v-model="draft" maxlength="24" aria-label="Новое название категории" />
        <button type="submit" :disabled="busy">Сохранить</button>
        <button type="button" class="link" @click="renaming = false">Отмена</button>
      </form>
      <span class="count-pill">{{ posts.length }}</span>
    </div>
    <p class="muted">
      <template v-if="draftCount">Черновиков {{ draftCount }}. </template>
      <template v-if="hidden">Скрыто, видите только вы. </template>
      <template v-if="custom && !posts.length">Поставьте категорию при публикации или правке поста.</template>
      <template v-else-if="custom">Категория останется на странице, пока вы её не удалите.</template>
      <template v-else>Если постов не останется, категория пропадёт. Её снова можно поставить при правке поста.</template>
    </p>
    <div v-if="posts.length" class="segment" role="group" aria-label="Кто видит">
      <button type="button" :class="{ active: visibility === 'self' }" @click="visibility = 'self'">Только я</button>
      <button type="button" :class="{ active: visibility === 'friends' }" @click="visibility = 'friends'">Друзья</button>
      <button type="button" :class="{ active: visibility === 'close' }" @click="visibility = 'close'">Близкие</button>
      <button type="button" :class="{ active: visibility === 'everyone' }" @click="visibility = 'everyone'">Все</button>
    </div>
    <div class="actions">
      <button
        v-if="posts.length"
        type="button"
        class="primary"
        :disabled="busy"
        @click="emit('run', { action: 'visibility', visibility })"
      >
        Применить ко всем
      </button>
      <button
        v-if="posts.length"
        type="button"
        :disabled="busy || hidden"
        @click="emit('run', { action: 'visibility', visibility: 'self' })"
      >
        Скрыть
      </button>
      <button v-if="custom && !renaming" type="button" :disabled="busy" @click="startRename">Переименовать</button>
      <button
        v-if="!custom && posts.length"
        type="button"
        :disabled="busy"
        @click="emit('run', { action: 'clear' }, `Убрать категорию «${categoryLabel(chip)}»? Посты останутся без категории.`)"
      >
        Убрать категорию
      </button>
      <button v-if="custom" type="button" :disabled="busy" @click="emit('remove')">Удалить категорию</button>
      <button
        v-if="posts.length"
        type="button"
        class="danger"
        :disabled="busy"
        @click="emit('run', { action: 'delete' }, `Удалить категорию «${categoryLabel(chip)}» вместе с ${posts.length} постами?`)"
      >
        Удалить с постами
      </button>
    </div>
  </section>
</template>
