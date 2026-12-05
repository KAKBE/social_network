<script setup>
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { api } from "../api.js";
import { PLACE_CATEGORIES } from "../categories.js";
import { matchingGroup } from "../mapClusters.js";
import { mutualLabel } from "../people.js";
import { canOpenProfileMap, postsForChip } from "../profileMap.js";
import Icon from "./Icon.vue";
import profileMap from "../assets/figma/profile-map.svg";
import CollectionCover from "./CollectionCover.vue";
import CategoryTools from "./CategoryTools.vue";
import FriendDirectory from "./FriendDirectory.vue";
import FriendRail from "./FriendRail.vue";
import MapSheet from "./MapSheet.vue";
import MapView from "./MapView.vue";
import ProfileEditForm from "./ProfileEditForm.vue";
import RecommendationCard from "./RecommendationCard.vue";

const props = defineProps({
  publicId: { type: String, required: true },
  lists: { type: Array, required: true },
  availablePosts: { type: Array, default: () => [] },
  config: { type: Object, required: true },
  active: { type: Boolean, default: true },
  incoming: { type: Array, default: () => [] },
  answerBusy: { type: Boolean, default: false },
  profileReload: { type: Number, default: 0 },
});
const emit = defineEmits(["back", "open", "edit", "open-profile", "to-list", "settings", "saved", "add", "show-on-map", "managed", "answer", "collection", "search"]);

const page = ref(null);
const posts = ref([]);
const error = ref("");
const chip = ref("all");
const showMap = ref(false);
const mapGroup = ref([]);
const categoryVisibility = ref("friends");
const categoryBusy = ref(false);
const customCategories = ref([]);
const addingCategory = ref(false);
const categoryName = ref("");
const editing = ref(false);
const friendsOpen = ref(false);
const listKind = ref("friends");
const directory = ref([]);
const friendError = ref("");
const friendsBusy = ref(false);
const answering = ref(false);
const visibility = ref("everyone");
const ownFace = ref("");
const faces = ref({});

let ownUrl = "";
const faceUrls = {};

const fullName = computed(() => [page.value?.display_name, page.value?.surname].filter(Boolean).join(" "));
const letter = computed(() => (page.value?.display_name || "?").trim().charAt(0).toUpperCase());
const shownFriends = computed(() => (page.value?.friends ?? []).slice(0, 6));
const usedCategories = computed(() => {
  const builtins = PLACE_CATEGORIES.filter((item) =>
    posts.value.some((post) => post.category === item.id && post.status !== "draft"),
  );
  const known = new Set(PLACE_CATEGORIES.map((item) => item.id));
  const fromPosts = posts.value
    .filter((post) => post.category && !known.has(post.category) && post.status !== "draft")
    .map((post) => post.category);
  const own = page.value?.is_self ? customCategories.value.map((item) => item.title) : [];
  const custom = [...new Set([...own, ...fromPosts])].map((title) => ({ id: title, label: title }));
  return [...builtins, ...custom];
});
const isCustom = computed(
  () => page.value?.is_self && customCategories.value.some((item) => item.title === chip.value),
);
const hasDrafts = computed(() => posts.value.some((post) => post.status === "draft"));
const visiblePosts = computed(() => postsForChip(posts.value, chip.value));
const coverPosts = computed(() => {
  const records = new Map();
  for (const post of [...posts.value, ...props.availablePosts]) {
    const placeId = post.place?.id;
    if (placeId && post.photos?.length && !records.has(placeId)) records.set(placeId, post);
  }
  return records;
});
const canMap = computed(() => canOpenProfileMap(posts.value, chip.value));
const categoryPosts = computed(() => posts.value.filter((post) => post.category === chip.value));
const categoryDraftCount = computed(() => categoryPosts.value.filter((post) => post.status === "draft").length);
const categoryHidden = computed(
  () => categoryPosts.value.length > 0 && categoryPosts.value.every((post) => post.visibility === "self"),
);

function releaseFaces() {
  if (ownUrl) URL.revokeObjectURL(ownUrl);
  ownUrl = "";
  ownFace.value = "";
  for (const url of Object.values(faceUrls)) URL.revokeObjectURL(url);
  for (const key of Object.keys(faceUrls)) delete faceUrls[key];
  faces.value = {};
}

async function loadFace(person, seq) {
  if (!person.has_avatar || faceUrls[person.public_id]) return;
  const blob = await api.userAvatar(person.public_id);
  if (seq !== loadSeq) return;
  faceUrls[person.public_id] = URL.createObjectURL(blob);
  faces.value = { ...faces.value, [person.public_id]: faceUrls[person.public_id] };
}

let loadSeq = 0;
let friendSeq = 0;
const root = ref(null);

async function load() {
  const seq = ++loadSeq;
  const requested = props.publicId;
  const stale = () => seq !== loadSeq || requested !== props.publicId;
  error.value = "";
  releaseFaces();
  const [profile, recommendations] = await Promise.all([
    api.profile(requested),
    api.profileRecommendations(requested),
  ]);
  if (stale()) return;
  let nextVisibility = visibility.value;
  let nextFace = "";
  if (profile.is_self) {
    const me = await api.me();
    if (stale()) return;
    nextVisibility = me.profile_visibility;
    if (me.has_avatar) {
      const blob = await api.avatarBlob();
      if (stale()) return;
      nextFace = URL.createObjectURL(blob);
    }
  } else if (profile.has_avatar) {
    const blob = await api.userAvatar(profile.public_id);
    if (stale()) {
      return;
    }
    nextFace = URL.createObjectURL(blob);
  }
  const nextCategories = profile.is_self ? await api.myCategories() : [];
  if (stale()) {
    if (nextFace) URL.revokeObjectURL(nextFace);
    return;
  }
  page.value = profile;
  posts.value = recommendations;
  customCategories.value = nextCategories;
  visibility.value = nextVisibility;
  ownUrl = nextFace;
  ownFace.value = nextFace;
  const people = [...profile.friends, ...profile.mutual];
  await Promise.all(people.map((person) => loadFace(person, seq).catch(() => {})));
}

function onProfileGroups(groups) {
  if (!mapGroup.value.length) return;
  const match = matchingGroup(
    mapGroup.value,
    groups.map((items) => ({ items })),
  );
  mapGroup.value = match ? match.items : [];
}

function openFromProfileMap(item) {
  mapGroup.value = [];
  emit("open", item);
}

function editFromProfileMap(item) {
  mapGroup.value = [];
  emit("edit", item);
}

function showProfilePlace(item) {
  mapGroup.value = [];
  emit("show-on-map", item);
}

watch(
  () => props.answerBusy,
  (busy) => {
    const current = page.value;
    if (!busy && current && props.incoming.includes(current.username)) answering.value = false;
  },
);

watch(
  () => page.value?.relation,
  (relation) => {
    if (relation !== "incoming") answering.value = false;
  },
);

async function reloadAnswer() {
  try {
    await load();
    if (page.value?.relation === "incoming") answering.value = false;
  } catch (err) {
    error.value = err.message;
    answering.value = false;
  }
}

watch(
  () => props.profileReload,
  (value) => {
    if (!value || !page.value) return;
    reloadAnswer();
  },
);

watch(
  () => props.incoming.join("\0"),
  () => {
    const current = page.value;
    if (!current || current.relation !== "incoming") return;
    if (props.incoming.includes(current.username)) return;
    reloadAnswer();
  },
);

function answerRequest(accept) {
  if (answering.value || props.answerBusy || !page.value) return;
  answering.value = true;
  emit("answer", { username: page.value.username, accept });
}

watch(canMap, (allowed) => {
  if (!allowed) showMap.value = false;
});

watch(showMap, (shown) => {
  if (!shown) mapGroup.value = [];
});

watch(posts, () => {
  if (chip.value === "all" || chip.value === "drafts") return;
  if (customCategories.value.some((item) => item.title === chip.value)) return;
  const stillPublished = posts.value.some((post) => post.category === chip.value && post.status !== "draft");
  if (!stillPublished) chip.value = "all";
});

watch(categoryPosts, (rows) => {
  if (!rows.length) return;
  const values = new Set(rows.map((post) => post.visibility));
  const only = values.size === 1 ? [...values][0] : "";
  if (["self", "friends", "close", "everyone"].includes(only)) categoryVisibility.value = only;
});

watch(
  () => [props.publicId, props.active],
  ([id, active], previous) => {
    if (!active) {
      mapGroup.value = [];
      return;
    }
    if (!previous || previous[0] !== id) {
      answering.value = false;
      chip.value = "all";
      showMap.value = false;
      editing.value = false;
      friendsOpen.value = false;
      directory.value = [];
      friendSeq += 1;
    }
    load().catch((err) => {
      error.value = err.message;
    });
  },
  { immediate: true },
);

onBeforeUnmount(releaseFaces);

function chooseCategory(next) {
  chip.value = next;
  const rows = posts.value.filter((post) => post.category === next);
  const values = new Set(rows.map((post) => post.visibility));
  const only = values.size === 1 ? [...values][0] : "";
  categoryVisibility.value = ["self", "friends", "close", "everyone"].includes(only) ? only : "friends";
}

async function createCategory() {
  const title = categoryName.value.trim();
  if (!title) return;
  error.value = "";
  categoryBusy.value = true;
  try {
    const created = await api.createCategory(title);
    categoryName.value = "";
    addingCategory.value = false;
    customCategories.value = [...customCategories.value, created];
    chooseCategory(created.title);
  } catch (err) {
    error.value = err.message;
  } finally {
    categoryBusy.value = false;
  }
}

async function saveCategoryRename(title) {
  error.value = "";
  categoryBusy.value = true;
  const previous = chip.value;
  try {
    const renamed = await api.renameCategory(previous, title);
    chip.value = renamed.title;
    await load();
    emit("managed");
  } catch (err) {
    error.value = err.message;
  } finally {
    categoryBusy.value = false;
  }
}

async function removeCustomCategory() {
  if (!window.confirm(`Удалить категорию «${chip.value}»? Посты останутся без категории.`)) return;
  error.value = "";
  categoryBusy.value = true;
  try {
    await api.deleteCategory(chip.value);
    chip.value = "all";
    await load();
    emit("managed");
  } catch (err) {
    error.value = err.message;
  } finally {
    categoryBusy.value = false;
  }
}

async function runCategory(body, confirmText) {
  if (confirmText && !window.confirm(confirmText)) return;
  error.value = "";
  categoryBusy.value = true;
  try {
    await api.manageCategory(chip.value, body);
    await load();
    emit("managed");
  } catch (err) {
    error.value = err.message;
  } finally {
    categoryBusy.value = false;
  }
}

async function onAvatar(event) {
  const file = event.target.files?.[0];
  event.target.value = "";
  if (!file) return;
  error.value = "";
  try {
    const me = await api.uploadAvatar(file);
    emit("saved", me);
    await load();
  } catch (err) {
    error.value = err.message;
  }
}

async function onProfileSaved(me) {
  emit("saved", me);
  editing.value = false;
  try {
    await load();
  } catch (err) {
    error.value = err.message;
  }
}

async function addFriend() {
  error.value = "";
  try {
    await api.sendFriendRequest(page.value.username);
    await load();
  } catch (err) {
    error.value = err.message;
  }
}

async function toggleClose() {
  error.value = "";
  try {
    await api.setCloseFriend(page.value.username, !page.value.is_close);
    await load();
  } catch (err) {
    error.value = err.message;
  }
}

function leave() {
  if (!friendsOpen.value) {
    emit("back");
    return;
  }
  friendsOpen.value = false;
  root.value?.scrollTo?.(0, 0);
}

async function openDirectory(kind) {
  const seq = ++friendSeq;
  listKind.value = kind;
  friendsOpen.value = true;
  friendError.value = "";
  friendsBusy.value = true;
  root.value?.scrollTo?.(0, 0);
  try {
    const rows = await api.profileFriends(props.publicId);
    if (seq !== friendSeq) return;
    directory.value = kind === "mutual" ? rows.filter((person) => person.relation === "friend") : rows;
    await Promise.all(directory.value.map((person) => loadFace(person, loadSeq).catch(() => {})));
  } catch (err) {
    if (seq !== friendSeq) return;
    directory.value = [];
    friendError.value = err.message;
  } finally {
    if (seq === friendSeq) friendsBusy.value = false;
  }
}

function openFriends() {
  return openDirectory("friends");
}

function openMutual() {
  return openDirectory("mutual");
}

async function addFromList(person) {
  friendError.value = "";
  try {
    await api.sendFriendRequest(person.username);
    directory.value = directory.value.map((item) =>
      item.username === person.username ? { ...item, relation: "outgoing" } : item,
    );
  } catch (err) {
    friendError.value = err.message;
  }
}
</script>

<template>
  <section ref="root" class="page profile-page">
    <button class="back-control" type="button" @click="leave"><Icon name="back" />Назад</button>
    <p v-if="error" class="error">{{ error }}</p>
    <FriendDirectory
      v-if="friendsOpen"
      :kind="listKind"
      :owner="page?.is_self ? 'Ваш список' : fullName"
      :people="directory"
      :faces="faces"
      :busy="friendsBusy"
      :error="friendError"
      @open="emit('open-profile', $event)"
      @add="addFromList"
    />
    <template v-else-if="page && page.public_id === publicId">
      <div class="profile-banner">
      <div class="profile-banner-info">
      <header class="profile-head">
        <label v-if="page.is_self" class="face-button">
          <img v-if="ownFace" class="avatar profile-avatar" :src="ownFace" alt="Фото профиля" />
          <span v-else class="avatar-letter">{{ letter }}</span>
          <input class="file-hidden" type="file" accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp" @change="onAvatar" />
        </label>
        <div v-else class="face-button">
          <img v-if="ownFace" class="avatar profile-avatar" :src="ownFace" alt="" />
          <span v-else class="avatar-letter">{{ letter }}</span>
        </div>
        <div class="profile-id">
          <h2>{{ fullName }}</h2>
          <p class="profile-tag">@{{ page.username }}</p>
          <p v-if="page.bio" class="profile-bio">{{ page.bio }}</p>
        </div>
      </header>
      <div class="profile-actions">
        <button v-if="page.is_self" type="button" @click="editing = !editing"><Icon name="pencil" />{{ editing ? "Закрыть" : "Редактировать" }}</button>
        <button v-if="page.is_self" type="button" @click="emit('settings')">Настройки</button>
        <button v-if="page.relation === 'none'" class="primary" @click="addFriend">Добавить в друзья</button>
        <p v-if="page.relation === 'outgoing'" class="muted">Заявка отправлена</p>
        <div v-if="page.relation === 'incoming'" class="stack profile-answer">
          <p class="muted">Хочет добавить вас</p>
          <div class="card-actions">
            <button class="primary" :disabled="answerBusy || answering" @click="answerRequest(true)">Принять</button>
            <button :disabled="answerBusy || answering" @click="answerRequest(false)">Отклонить</button>
          </div>
        </div>
        <button v-if="page.relation === 'friend'" @click="toggleClose">
          {{ page.is_close ? "Убрать из близких" : "В близкие друзья" }}
        </button>
      </div>

      </div>
      <button v-if="canMap" class="profile-map-preview" type="button" @click="showMap = true; root?.querySelector('#profile-recommendations')?.scrollIntoView({ block: 'start' })">
        <img :src="profileMap" alt="" />
        <span><Icon name="pin" />{{ page.is_self ? "Мои места" : "Места на карте" }}</span>
      </button>
      </div>

      <ProfileEditForm
        v-if="editing"
        :page="page"
        :visibility="visibility"
        @saved="onProfileSaved"
        @error="error = $event"
      />

      <section v-if="page.is_self" class="profile-collections">
        <div class="section-head">
          <h2>Мои подборки</h2>
          <span class="collection-private"><Icon name="lock" />Только вам</span>
        </div>
        <div v-if="lists.length" class="collection-covers">
          <CollectionCover
            v-for="list in lists"
            :key="list.id"
            :collection="list"
            :posts-by-place="coverPosts"
            @open="emit('collection', $event)"
          />
        </div>
        <button v-else type="button" class="primary" @click="emit('collection')"><Icon name="add" />Новая подборка</button>
      </section>

      <div class="profile-columns">
      <section id="profile-recommendations" class="profile-recommendations">
      <div class="section-head">
        <div class="section-title">
          <h2>Рекомендации</h2>
          <span class="muted">{{ visiblePosts.length }}</span>
        </div>
        <div v-if="canMap" class="chips view-switch">
          <button type="button" class="chip" :class="{ active: !showMap }" @click="showMap = false">Список</button>
          <button type="button" class="chip" :class="{ active: showMap }" @click="showMap = true">Карта</button>
        </div>
      </div>
      <div class="chips">
        <button type="button" class="chip" :class="{ active: chip === 'all' }" @click="chip = 'all'">Все</button>
        <button
          v-for="item in usedCategories"
          :key="item.id"
          type="button"
          class="chip"
          :class="{ active: chip === item.id }"
          @click="chooseCategory(item.id)"
        >
          {{ item.label }}
        </button>
        <button v-if="hasDrafts" type="button" class="chip" :class="{ active: chip === 'drafts' }" @click="chip = 'drafts'">
          Черновики
        </button>
        <button v-if="page.is_self" type="button" class="chip" :class="{ active: addingCategory }" @click="addingCategory = !addingCategory">
          Новая
        </button>
      </div>
      <form v-if="page.is_self && addingCategory" class="search category-create" @submit.prevent="createCategory">
        <input v-model="categoryName" maxlength="24" placeholder="Например, кофе" aria-label="Название категории" />
        <button class="primary" :disabled="categoryBusy">Добавить</button>
      </form>
      <CategoryTools
        v-if="page.is_self && (categoryPosts.length || isCustom)"
        v-model:visibility="categoryVisibility"
        :chip="chip"
        :posts="categoryPosts"
        :custom="isCustom"
        :hidden="categoryHidden"
        :draft-count="categoryDraftCount"
        :busy="categoryBusy"
        @rename="saveCategoryRename"
        @remove="removeCustomCategory"
        @run="runCategory"
      />
      <button v-if="page.is_self && chip === 'all' && !posts.length" class="empty-feed" @click="emit('add')">
        Рекомендаций нет, но вы можете добавить свою
      </button>
      <p v-else-if="chip === 'all' && !page.is_self && page.relation !== 'friend' && !posts.length" class="muted">
        Рекомендации видны друзьям.
      </p>
      <p v-else-if="chip === 'all' && !page.is_self && page.relation === 'friend' && !visiblePosts.length" class="muted">
        Рекомендаций пока нет.
      </p>
      <p v-else-if="chip !== 'all' && chip !== 'drafts' && !visiblePosts.length" class="muted">
        В этой категории пока нет рекомендаций.
      </p>
      <div v-if="showMap && canMap" class="embedded-map-area">
      <MapView
        v-if="showMap"
        :items="visiblePosts"
        :config="config"
        embedded
        fit
        :active="active"
        @select="mapGroup = $event"
        @groups="onProfileGroups"
        @dismiss="mapGroup = []"
      />
      <MapSheet
        v-if="active && showMap && mapGroup.length"
        :own-profile="page.is_self"
        :items="mapGroup"
        :lists="lists"
        @close="mapGroup = []"
        @open="openFromProfileMap"
        @edit="editFromProfileMap"
        @open-author="emit('open-profile', $event)"
        @to-list="emit('to-list', $event)"
        @show-on-map="showProfilePlace"
      />
      </div>
      <template v-if="!showMap">
      <RecommendationCard
        v-for="item in visiblePosts"
        :key="item.id"
        :item="item"
        :lists="lists"
        :show-map-button="item.on_map"
        :show-list-button="item.on_map"
        @open="emit('open', item)"
        @edit="emit('edit', item)"
        @open-author="emit('open-profile', $event)"
        @to-list="emit('to-list', $event)"
        @show-on-map="emit('show-on-map', $event)"
      />
      </template>
      </section>
      <aside class="profile-people">
        <div class="section-head">
          <h2>Друзья</h2>
          <button v-if="page.is_self" type="button" @click="emit('search')"><Icon name="search" />Найти</button>
        </div>
      <p v-if="page.friend_count !== null" class="profile-stats">
        <button class="link" @click="openFriends">{{ page.friend_count }} друзей</button>
      </p>

      <FriendRail v-if="shownFriends.length" :people="shownFriends" :faces="faces" @open="emit('open-profile', $event)" />
      <div v-if="page.mutual_count" class="mutual">
        <button class="link" @click="openMutual">{{ mutualLabel(page.mutual_count) }}</button>
        <FriendRail :people="page.mutual" :faces="faces" @open="emit('open-profile', $event)" />
      </div>

      </aside>
      </div>
    </template>
  </section>
</template>
