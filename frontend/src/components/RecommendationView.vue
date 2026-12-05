<script setup>
import { computed, nextTick, onBeforeUnmount, ref, watch } from "vue";
import { api } from "../api.js";
import { categoryChoices, categoryLabel } from "../categories.js";
import Icon from "./Icon.vue";
import MapView from "./MapView.vue";

const props = defineProps({
  item: { type: Object, required: true },
  config: { type: Object, required: true },
  lists: { type: Array, required: true },
  editOnOpen: { type: Boolean, default: false },
});
const emit = defineEmits(["back", "liked", "to-list", "deleted", "open-author", "viewed"]);

const current = ref(props.item);
const error = ref("");
const gallery = ref(null);
const galleryIndex = ref(0);
let galleryDrag = null;
const placeMap = computed(() => Number.isFinite(current.value.place.lat) && Number.isFinite(current.value.place.lon));
const photosPending = ref(false);
const detailsPending = ref(true);
const canLike = computed(() => current.value.on_map && current.value.status === "published");
const slideLabels = computed(() => [
  ...photos.value.map((_, index) => `Фото ${index + 1}`),
  ...(placeMap.value ? ["Карта места"] : []),
]);
const privacyText = computed(() => ({
  friends: "Друзьям",
  close: "Близким друзьям",
  allow: "Выбранным друзьям",
  deny: "Друзьям с исключениями",
  everyone: "Всем",
  self: "Только вам",
})[current.value.visibility]);
function setSlide(index) {
  const view = gallery.value;
  view?.scrollTo({ left: index * view.clientWidth });
}
function onGalleryScroll() {
  const view = gallery.value;
  galleryIndex.value = view?.clientWidth ? Math.round(view.scrollLeft / view.clientWidth) : 0;
}

function startGallerySwipe(event) {
  if (!event.isPrimary || event.button !== 0 || slideLabels.value.length < 2) return;
  galleryDrag = { id: event.pointerId, x: event.clientX, y: event.clientY };
  event.currentTarget.setPointerCapture(event.pointerId);
}

function finishGallerySwipe(event) {
  if (galleryDrag?.id !== event.pointerId) return;
  const dx = event.clientX - galleryDrag.x;
  const dy = event.clientY - galleryDrag.y;
  galleryDrag = null;
  if (Math.abs(dx) < 36 || Math.abs(dx) <= Math.abs(dy)) return;
  const next = galleryIndex.value + (dx < 0 ? 1 : -1);
  setSlide(Math.max(0, Math.min(next, slideLabels.value.length - 1)));
}
const photos = ref([]);
const editing = ref(false);
const busy = ref(false);
const friends = ref([]);
const name = ref("");
const text = ref("");
const visibility = ref("friends");
const category = ref("");
const extraCategories = ref([]);
const choices = computed(() => categoryChoices(extraCategories.value));
const audience = ref([]);

let photoGeneration = 0;

function revokePhotos() {
  for (const photo of photos.value) URL.revokeObjectURL(photo.url);
  photos.value = [];
}

async function loadPhotos(item) {
  const generation = ++photoGeneration;
  const requested = item.photos ?? [];
  photosPending.value = requested.length > 0;
  const results = await Promise.allSettled(requested.map(async (photo) => ({
    id: photo.id,
    blob: await api.recommendationPhotoBlob(item.id, photo.id),
  })));
  if (generation !== photoGeneration) return;
  revokePhotos();
  photos.value = results
    .filter((result) => result.status === "fulfilled")
    .map(({ value }) => ({ id: value.id, url: URL.createObjectURL(value.blob) }));
  if (requested.length && !photos.value.length) error.value = "Не удалось загрузить фотографии";
  galleryIndex.value = 0;
  photosPending.value = false;
  await nextTick();
  setSlide(0);
}

watch(
  () => [current.value.id, ...(current.value.photos ?? []).map((photo) => photo.id)].join(","),
  () => {
    loadPhotos(current.value).catch((err) => {
      error.value = err.message;
    });
  },
  { immediate: true },
);

onBeforeUnmount(() => {
  photoGeneration += 1;
  revokePhotos();
});

async function openPage(item) {
  current.value = item;
  error.value = "";
  detailsPending.value = true;
  try {
    current.value = await api.recommendation(item.id);
    emit("viewed", current.value);
    if (props.editOnOpen && current.value.is_own) await startEdit();
  } catch (err) {
    error.value = err.message;
  } finally {
    detailsPending.value = false;
  }
}

watch(
  () => [props.item.id, props.editOnOpen],
  ([id, editing], previous) => {
    const openedAnother = !previous || previous[0] !== id;
    const askedToEdit = Boolean(editing) && (!previous || !previous[1]);
    if (openedAnother || askedToEdit) openPage(props.item);
  },
  { immediate: true },
);

async function publish() {
  error.value = "";
  try {
    current.value = await api.publishRecommendation(current.value.id);
    emit("liked", current.value);
  } catch (err) {
    error.value = err.message;
  }
}

async function like() {
  if (!canLike.value) return;
  error.value = "";
  try {
    current.value = await api.toggleLike(current.value.id);
    emit("liked", current.value);
  } catch (err) {
    error.value = err.message;
  }
}

async function addPhoto(event) {
  const file = event.target.files?.[0];
  event.target.value = "";
  if (!file) return;
  error.value = "";
  try {
    current.value = await api.uploadRecommendationPhoto(current.value.id, file);
    emit("liked", current.value);
  } catch (err) {
    error.value = err.message;
  }
}

async function replacePhoto(photoId, event) {
  const file = event.target.files?.[0];
  event.target.value = "";
  if (!file) return;
  error.value = "";
  try {
    current.value = await api.replaceRecommendationPhoto(current.value.id, photoId, file);
    emit("liked", current.value);
    await loadPhotos(current.value);
  } catch (err) {
    error.value = err.message;
  }
}

async function startEdit() {
  error.value = "";
  name.value = current.value.place.name;
  text.value = current.value.text;
  visibility.value = current.value.visibility;
  category.value = current.value.category || "";
  audience.value = [...(current.value.audience ?? [])];
  editing.value = true;
  try {
    const [people, categories] = await Promise.all([api.friends(), api.myCategories()]);
    friends.value = people;
    extraCategories.value = categories;
  } catch (err) {
    error.value = err.message;
  }
}

async function saveEdit() {
  error.value = "";
  busy.value = true;
  try {
    current.value = await api.updateRecommendation(current.value.id, {
      name: name.value.trim(),
      text: text.value.trim(),
      visibility: visibility.value,
      category: category.value,
      audience: visibility.value === "allow" || visibility.value === "deny" ? audience.value : [],
    });
    editing.value = false;
    emit("liked", current.value);
  } catch (err) {
    error.value = err.message;
  } finally {
    busy.value = false;
  }
}

async function remove() {
  if (!window.confirm("Удалить рекомендацию? В списках других людей останется только место.")) return;
  error.value = "";
  busy.value = true;
  try {
    await api.deleteRecommendation(current.value.id);
    emit("deleted", current.value.id);
  } catch (err) {
    error.value = err.message;
    busy.value = false;
  }
}

</script>

<template>
  <section class="page post-page">
    <div class="post-top">
      <button class="back-control" type="button" aria-label="Назад" @click="emit('back')"><Icon name="back" /><span>Назад</span></button>
      <span>Рекомендация</span>
      <button v-if="current.is_own && !editing" class="icon" type="button" aria-label="Изменить" @click="startEdit">
        <Icon name="pencil" />
      </button>
    </div>
    <form v-if="editing" class="stack edit-sheet" @submit.prevent="saveEdit">
      <h2>Изменение</h2>
      <label>Название <input v-model="name" maxlength="200" required /></label>
      <label>Рекомендация <textarea v-model="text" rows="4" maxlength="2000" required /></label>
      <label>
        Категория
        <select v-model="category" aria-label="Категория">
          <option value="">Без категории</option>
          <option v-for="item in choices" :key="item.id" :value="item.id">{{ item.label }}</option>
        </select>
      </label>
      <label>
        Кто видит
        <select v-model="visibility" aria-label="Кто видит">
          <option value="friends">Друзья</option>
          <option value="close">Близкие друзья</option>
          <option value="allow">Только выбранные друзья</option>
          <option value="deny">Все друзья, кроме выбранных</option>
          <option value="everyone">Все</option>
          <option value="self">Только я</option>
        </select>
      </label>
      <fieldset v-if="visibility === 'allow' || visibility === 'deny'">
        <legend>Друзья</legend>
        <label v-for="friend in friends" :key="friend.id">
          <input v-model="audience" type="checkbox" :value="friend.username" />
          {{ friend.display_name }} @{{ friend.username }}
        </label>
      </fieldset>
      <div v-if="photos.length" class="photo-row">
        <figure v-for="photo in photos" :key="photo.id" class="photo-frame">
          <img :src="photo.url" alt="Фото места" />
          <label class="photo-replace">
            Заменить
            <input class="file-hidden" type="file" accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp" @change="replacePhoto(photo.id, $event)" />
          </label>
        </figure>
      </div>
      <label v-if="(current.photos?.length ?? 0) < 5" class="photo-add">
        <Icon name="image" />
        Добавить фото
        <input class="file-hidden" type="file" accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp" @change="addPhoto" />
      </label>
      <div class="actions">
        <button class="primary" :disabled="busy">Сохранить</button>
        <button v-if="current.status === 'draft'" type="button" :disabled="busy" @click="publish">Опубликовать</button>
        <button type="button" class="link" @click="editing = false">Отмена</button>
      </div>
      <button type="button" class="danger" :disabled="busy" @click="remove">Удалить рекомендацию</button>
    </form>
    <template v-else>
      <p v-if="categoryLabel(current.category)" class="post-category">{{ categoryLabel(current.category) }}</p>
      <h1>{{ current.place.name }}</h1>
      <p v-if="current.place.address" class="muted">{{ current.place.address }}</p>
      <p v-if="photosPending || (detailsPending && !photos.length)" class="post-photo-loading muted" role="status">Загружаем фотографии…</p>
      <div v-else-if="slideLabels.length" class="post-media">
        <div
          ref="gallery"
          class="post-gallery"
          tabindex="0"
          aria-label="Фотографии и карта места"
          @scroll.passive="onGalleryScroll"
          @pointerdown="startGallerySwipe"
          @pointerup="finishGallerySwipe"
          @pointercancel="galleryDrag = null"
          @keydown.left.prevent="setSlide(Math.max(0, galleryIndex - 1))"
          @keydown.right.prevent="setSlide(Math.min(slideLabels.length - 1, galleryIndex + 1))"
        >
          <div v-for="photo in photos" :key="photo.id" class="post-slide"><img :src="photo.url" alt="Фото места" draggable="false" /></div>
          <div v-if="placeMap" class="post-slide gallery-map">
            <MapView
              v-if="galleryIndex === photos.length"
              :items="[current]"
              :config="config"
              :interactive="false"
              embedded
              fit
            />
          </div>
        </div>
        <div v-if="slideLabels.length > 1" class="gallery-dots" aria-label="Выбрать фото или карту">
          <button v-for="(label, index) in slideLabels" :key="label" type="button" :aria-label="label" :aria-pressed="galleryIndex === index" @click="setSlide(index)"></button>
        </div>
      </div>
      <p class="post-author">
        <span>{{ current.author.display_name?.charAt(0).toUpperCase() }}</span>
        <button class="link" type="button" @click="emit('open-author', current.author.public_id)">{{ current.author.display_name }}</button>
      </p>
      <p v-if="current.text" class="post-copy">{{ current.text }}</p>
      <p v-if="privacyText" class="post-privacy"><Icon name="lock" />{{ privacyText }}</p>
      <div class="actions">
        <button v-if="canLike" class="primary" type="button" @click="emit('to-list', current)"><Icon name="bookmark" />Сохранить</button>
        <button
          v-if="canLike"
          class="post-like"
          type="button"
          :aria-label="current.liked ? 'Убрать лайк' : 'Лайк'"
          :aria-pressed="current.liked"
          @click="like"
        ><Icon :name="current.liked ? 'heart-filled' : 'heart'" /><span>{{ current.like_count }}</span></button>
        <button v-if="current.is_own && current.status === 'draft'" class="primary" type="button" @click="publish">Опубликовать</button>
      </div>
    </template>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
  </section>
</template>
