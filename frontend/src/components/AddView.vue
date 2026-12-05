<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import L from "leaflet";
import Icon from "./Icon.vue";
import { api } from "../api.js";
import { categoryChoices } from "../categories.js";

const props = defineProps({
  config: { type: Object, required: true },
  active: { type: Boolean, default: true },
  lists: { type: Array, required: true },
});
const emit = defineEmits(["created"]);

const query = ref("");
const results = ref([]);
const searchMessage = ref("");
const searching = ref(false);
const point = ref(null);
const pointFromAddress = ref(false);
const pointCorrected = ref(false);
const address = ref("");
const city = ref("");
const name = ref("");
const text = ref("");
const error = ref("");
const saving = ref(false);
const friends = ref([]);
const visibility = ref("friends");
const category = ref("");
const audience = ref([]);
const files = ref([]);
const extraCategories = ref([]);
const choices = computed(() => categoryChoices(extraCategories.value));
const listId = ref("");
const mapOpen = ref(false);
const publishAt = ref("");

const container = ref(null);
let map = null;
let pin = null;
let addressRequest = 0;

const pinIcon = L.divIcon({ className: "pin", iconSize: [18, 18], iconAnchor: [9, 9] });

function onDrag() {
  const latlng = pin.getLatLng();
  const hadAddress = Boolean(address.value);
  point.value = { lat: latlng.lat, lon: latlng.lng };
  if (hadAddress) pointCorrected.value = true;
  pointFromAddress.value = false;
  showAddress(latlng.lat, latlng.lng);
}

function setPoint(lat, lon) {
  point.value = { lat, lon };
  if (pin) pin.setLatLng([lat, lon]);
  else {
    pin = L.marker([lat, lon], { icon: pinIcon, draggable: true }).addTo(map);
    pin.on("dragend", onDrag);
  }
  map.setView([lat, lon], Math.max(map.getZoom(), 15));
}

async function showAddress(lat, lon) {
  const request = ++addressRequest;
  address.value = city.value = "";
  try {
    const response = await api.reverse(lat, lon);
    if (request === addressRequest && response.address) {
      address.value = response.address;
      city.value = response.city || "";
    }
  } catch (error) {
    if (request !== addressRequest) return;
    city.value = "";
    searchMessage.value = error.message;
  }
}

// Search runs only on an explicit button press: the Nominatim policy forbids search-as-you-type.
async function search() {
  searchMessage.value = "";
  results.value = [];
  searching.value = true;
  try {
    const response = await api.geocode(query.value.trim());
    results.value = response.results;
    if (!response.results.length) searchMessage.value = "Ничего не найдено, отметьте место на карте";
  } catch (e) {
    searchMessage.value = e.message;
  } finally {
    searching.value = false;
  }
}

function onFiles(event) {
  files.value = [...event.target.files].slice(0, 5);
}

function choose(result) {
  addressRequest += 1;
  address.value = result.display_name;
  city.value = result.city || "";
  if (!name.value) name.value = result.display_name.split(",")[0];
  results.value = [];
  setPoint(result.lat, result.lon);
  pointFromAddress.value = true;
  pointCorrected.value = false;
}

async function publish(event) {
  if (saving.value) return;
  const draft = event.submitter?.value === "draft";
  error.value = "";
  if (!point.value) {
    error.value = "Выберите адрес или отметьте место на карте";
    return;
  }
  saving.value = true;
  try {
    const publication = !draft && publishAt.value ? new Date(publishAt.value).toISOString() : null;
    const scheduled = Boolean(publication && Date.parse(publication) > Date.now());
    const collectionId = listId.value ? Number(listId.value) : null;
    let rec = await api.createRecommendation({
      name: name.value.trim(),
      address: address.value,
      lat: point.value.lat,
      lon: point.value.lon,
      text: text.value.trim(),
      point_corrected: pointCorrected.value,
      city: city.value,
      visibility: visibility.value,
      category: category.value,
      audience: visibility.value === "allow" || visibility.value === "deny" ? audience.value : [],
      draft,
      publish_at: publication,
      list_id: collectionId,
    });
    let photoError = "";
    try {
      for (const file of files.value) rec = await api.uploadRecommendationPhoto(rec.id, file);
    } catch (e) {
      photoError = e.message;
    }
    addressRequest += 1;
    query.value = address.value = city.value = name.value = text.value = "";
    visibility.value = "friends";
    category.value = "";
    audience.value = [];
    files.value = [];
    mapOpen.value = false;
    publishAt.value = "";
    listId.value = "";
    point.value = null;
    pointFromAddress.value = false;
    pointCorrected.value = false;
    pin?.remove();
    pin = null;
    emit("created", rec, { photoError, scheduled, collectionId });
  } catch (e) {
    error.value = e.message;
  } finally {
    saving.value = false;
  }
}

async function loadFriends() {
  friends.value = await api.friends();
  try {
    extraCategories.value = await api.myCategories();
  } catch {
    extraCategories.value = [];
  }
}

watch(
  () => props.lists,
  (rows) => {
    if (listId.value && !rows.some((row) => String(row.id) === listId.value)) listId.value = "";
  },
);

onMounted(() => {
  loadFriends().catch(() => {});
  map = L.map(container.value, { zoomControl: false, attributionControl: false }).setView([55.751, 37.618], 11);
  L.tileLayer(props.config.tile_url, { maxZoom: 19 }).addTo(map);
  map.on("click", (e) => {
    const hadAddress = Boolean(address.value);
    setPoint(e.latlng.lat, e.latlng.lng);
    if (hadAddress) pointCorrected.value = true;
    pointFromAddress.value = false;
    showAddress(e.latlng.lat, e.latlng.lng);
  });
});

onBeforeUnmount(() => map?.remove());

watch(mapOpen, async (isOpen) => {
  if (!isOpen) return;
  await nextTick();
  map?.invalidateSize();
});

watch(
  () => props.active,
  (active) => {
    if (!active) return;
    if (map) setTimeout(() => map.invalidateSize(), 0);
    api.myCategories().then((rows) => {
      extraCategories.value = rows;
    }).catch(() => {});
  },
);
</script>

<template>
  <section class="page add-page">
    <h1>Добавить место</h1>
    <p class="page-intro">Поделитесь рекомендацией с друзьями</p>
    <div class="editor-section address-fields">
    <label for="place-address">Адрес</label>
    <form class="search" @submit.prevent="search">
      <input id="place-address" v-model="query" placeholder="Найдите адрес на карте" />
      <button :disabled="searching || query.trim().length < 3">Найти</button>
    </form>
    <p v-if="searchMessage" class="muted">{{ searchMessage }}</p>
    <ul v-if="results.length" class="results">
      <li v-for="r in results" :key="`${r.lat},${r.lon}`">
        <button class="link" @click="choose(r)">{{ r.display_name }}</button>
      </li>
    </ul>
    <button class="manual-map-toggle" type="button" :aria-expanded="mapOpen" @click="mapOpen = !mapOpen"><Icon name="pin" />{{ mapOpen ? "Свернуть карту" : "Отметить на карте" }}</button>
    <p v-if="point && !mapOpen" class="muted small">{{ address || "Точка отмечена" }}</p>
    <div v-show="mapOpen" ref="container" class="mini-map"></div>
    <p v-if="pointFromAddress && mapOpen" class="muted small">
      Точка найдена по адресу и может отличаться от места на сотни метров. Проверьте её и при необходимости нажмите на карту, чтобы поправить.
    </p>
    </div>
    <form class="stack recommendation-editor" @submit.prevent="publish">
      <div class="editor-section recommendation-info stack">
      <label>Название <input v-model="name" maxlength="200" required placeholder="Как называется место?" /></label>
      <label>
        Рекомендация
        <textarea v-model="text" rows="2" maxlength="2000" required placeholder="Что стоит попробовать или посмотреть?"></textarea>
      </label>
      <div class="editor-tools">
      <label>
        Категория
        <select v-model="category" aria-label="Категория">
          <option value="">Без категории</option>
          <option v-for="item in choices" :key="item.id" :value="item.id">{{ item.label }}</option>
        </select>
      </label>
      <label class="photo-add"><Icon name="image" />Добавить фото (до 5)
        <input class="file-hidden" type="file" accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp" multiple @change="onFiles" />
      </label>
      </div>
      <p v-if="files.length" class="muted small">Выбрано фото: {{ files.length }}</p>
      </div>
      <div class="editor-section stack">
      <h2 class="editor-label"><Icon name="lock" />Кто увидит рекомендацию?</h2>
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
      <details class="publish-options">
        <summary>Параметры публикации</summary>
        <label>
          Избранное
          <select v-model="listId" aria-label="Избранное">
            <option value="">Не добавлять</option>
            <option v-for="list in props.lists" :key="list.id" :value="String(list.id)">{{ list.title }}</option>
          </select>
        </label>
        <label>Опубликовать в <input v-model="publishAt" type="datetime-local" /></label>
      </details>
      </div>
      <div class="actions"><button type="submit" class="primary" :disabled="saving">Опубликовать</button>
        <button type="submit" class="secondary" value="draft" :disabled="saving">В черновик</button></div>
      <p v-if="error" class="error">{{ error }}</p>
    </form>
  </section>
</template>
