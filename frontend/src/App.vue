<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from "vue";
import { api, ApiError, getToken, sessionToken, setToken } from "./api.js";
import { bellCount, bellLabel, replyTitle } from "./bell.js";
import { feedEmpty, filterRecommendations, filterSummary, peopleDirectory } from "./feedList.js";
import { readStoredToken, restoreTab, screenFor, storeTab, TOKEN_KEY } from "./session.js";
import { readSavedRecommendationIds, savedRecommendationCandidates, writeSavedRecommendationIds } from "./savedRecommendation.js";
import { getSeries, measureFirstRender } from "./perf.js";
import LoginView from "./components/LoginView.vue";
import MapView from "./components/MapView.vue";
import MapSheet from "./components/MapSheet.vue";
import { matchingGroup } from "./mapClusters.js";
import FeedFilters from "./components/FeedFilters.vue";
import RecommendationCard from "./components/RecommendationCard.vue";
import AddView from "./components/AddView.vue";
import ListsView from "./components/ListsView.vue";
import SettingsView from "./components/SettingsView.vue";
import SearchView from "./components/SearchView.vue";
import RecommendationView from "./components/RecommendationView.vue";
import ProfileView from "./components/ProfileView.vue";
import PerfPanel from "./components/PerfPanel.vue";
import AppNav from "./components/AppNav.vue";
import Icon from "./components/Icon.vue";

// Only a page load that starts already logged in is a valid K2 sample: otherwise login time is included.
let measureThisLoad = Boolean(getToken());
let session = 0;

const user = ref(null);
const config = ref(null);
const feed = ref([]);
const seenIds = ref(new Set());
const feedScope = ref("new");
const feedCircle = ref("friends");
const feedPerson = ref("");
const appliedCity = ref("");
const friendOptions = ref([]);
const feedPeople = computed(() => peopleDirectory(friendOptions.value, user.value));
const closeUsernames = computed(() =>
  friendOptions.value.filter((friend) => friend.is_close).map((friend) => friend.username),
);
const feedQuery = computed(() => ({
  scope: feedScope.value,
  circle: feedCircle.value,
  person: feedPerson.value,
  city: appliedCity.value,
  seen: seenIds.value,
  closeUsernames: closeUsernames.value,
}));
const publishedFeed = computed(() => feed.value.filter((item) => item.status !== "draft"));
const shownFeed = computed(() => filterRecommendations(publishedFeed.value, feedQuery.value));
const feedPageSize = 12;
const feedLimit = ref(feedPageSize);
const feedPage = computed(() => shownFeed.value.slice(0, feedLimit.value));
const feedEmptyKind = computed(() => feedEmpty(publishedFeed.value, feedQuery.value));
const feedSummary = computed(() => {
  const person = feedPeople.value.find((item) => item.username === feedPerson.value);
  return filterSummary(shownFeed.value.length, {
    scope: feedScope.value,
    circle: feedCircle.value,
    personName: person?.displayName ?? "",
    city: appliedCity.value,
  });
});
const lists = ref([]);
const tab = ref("map");
const openedAdd = ref(false);
const openedMap = ref(false);
const profileId = ref("");
const profileReturn = ref("feed");
const profileStack = ref([]);
const openedFrom = ref("feed");
const mapGroup = ref([]);
const mapCategory = ref("");
const mapItems = computed(() => shownFeed.value.filter((item) =>
  item.on_map && (!mapCategory.value || item.category === mapCategory.value),
));
const mapFocusItems = computed(() => focusedMapPlace.value
  ? savedRecommendationCandidates(focusedMapPlace.value, mapItems.value)
  : mapGroup.value.length
  ? [...mapGroup.value, ...mapItems.value.filter((item) => !mapGroup.value.some((member) => member.id === item.id))]
  : mapItems.value);
const selectedListId = ref(null);
const savedRecommendationIds = ref(new Map());
const savedChoices = ref(null);
const focusedMapPlace = ref(null);
const headerAvatar = ref("");
const theme = ref("light");
const opened = ref(null);
const pendingRecommendation = ref(null);
const pendingPlace = computed(() => pendingRecommendation.value?.place ?? null);
const focus = ref(null);
const notice = ref("");
const loadError = ref("");
const screen = computed(() =>
  screenFor({
    user: user.value,
    token: sessionToken.value,
    loadError: loadError.value,
    config: config.value,
  }),
);
const lastPerf = ref(null);
const perfOpen = ref(false);
const notes = ref([]);
const unread = ref(0);
const requests = ref([]);
const replies = ref([]);
const deciding = ref(new Set());
const openingReplies = ref(new Set());
const profileAnswer = ref("");
const profileReload = ref(0);
const incomingNames = computed(() => requests.value.map((row) => row.username));
const attention = computed(() => bellCount(unread.value, requests.value, replies.value));
let feedServerMs = null;
let noticeTimer = 0;
let measured = false;
let poll = 0;
let requestEpoch = 0;
let replyEpoch = 0;

function flash(message) {
  notice.value = message;
  clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => (notice.value = ""), 3000);
}

function logout() {
  session += 1;
  if (!measured) measureThisLoad = false;
  if (getToken()) api.logout().catch(() => {});
  setToken(null);
  user.value = null;
  loadError.value = "";
  feed.value = [];
  seenIds.value = new Set();
  lists.value = [];
  friendOptions.value = [];
  feedScope.value = "new";
  feedCircle.value = "friends";
  feedPerson.value = "";
  appliedCity.value = "";
  mapGroup.value = [];
  opened.value = null;
  pendingRecommendation.value = null;
  profileId.value = "";
  profileStack.value = [];
  tab.value = "map";
  openedAdd.value = false;
  openedMap.value = false;
  lastPerf.value = null;
  notes.value = [];
  unread.value = 0;
  requests.value = [];
  replies.value = [];
  deciding.value = new Set();
  openingReplies.value = new Set();
  profileAnswer.value = "";
  clearInterval(poll);
  clearTimeout(noticeTimer);
  notice.value = "";
  mapCategory.value = "";
  selectedListId.value = null;
}

async function refreshRequests(stamp, { quiet = false } = {}) {
  const epoch = requestEpoch;
  try {
    const rows = await api.friendRequests();
    if (stamp !== session || !getToken() || epoch !== requestEpoch) return;
    requests.value = rows;
  } catch (err) {
    if (stamp !== session || !getToken() || quiet || epoch !== requestEpoch) return;
    flash(err.message);
  }
}

async function refreshReplies(stamp, { quiet = false } = {}) {
  const epoch = replyEpoch;
  try {
    const rows = await api.friendReplies();
    if (stamp !== session || !getToken() || epoch !== replyEpoch) return;
    replies.value = rows;
  } catch (err) {
    if (stamp !== session || !getToken() || quiet || epoch !== replyEpoch) return;
    flash(err.message);
  }
}

async function refreshNotes({ quietRequests = false } = {}) {
  const stamp = session;
  const data = await api.notifications();
  if (stamp !== session || !getToken()) return;
  notes.value = data.items;
  unread.value = data.unread;
  await refreshRequests(stamp, { quiet: quietRequests });
  await refreshReplies(stamp, { quiet: quietRequests });
}

function startPoll() {
  clearInterval(poll);
  poll = setInterval(() => {
    refreshNotes({ quietRequests: true }).catch(() => {});
  }, 10000);
}

watch(() => user.value?.public_id, (publicId) => {
  theme.value = "light";
  savedChoices.value = null;
  focusedMapPlace.value = null;
  savedRecommendationIds.value = publicId ? readSavedRecommendationIds(localStorage, publicId) : new Map();
  if (!publicId) return;
  tab.value = restoreTab(sessionStorage, publicId);
  if (tab.value !== "map") measureThisLoad = false;
  try {
    if (localStorage.getItem(`posledu-theme-${publicId}`) === "dark") theme.value = "dark";
  } catch {
    // The light design also works without browser storage.
  }
});
watch(theme, (value) => {
  document.documentElement.dataset.theme = value;
}, { immediate: true });

watch(user, async (value, _previous, onCleanup) => {
  let cancelled = false;
  let url = "";
  onCleanup(() => {
    cancelled = true;
    if (url) URL.revokeObjectURL(url);
    headerAvatar.value = "";
  });
  if (!value?.has_avatar) return;
  try {
    const blob = await api.avatarBlob();
    if (cancelled) return;
    url = URL.createObjectURL(blob);
    headerAvatar.value = url;
  } catch {
    // The user's initial is available even when their photo cannot be fetched.
  }
});

function saveTheme(me) {
  theme.value = me.theme;
  try {
    localStorage.setItem(`posledu-theme-${me.public_id}`, me.theme);
  } catch {
    // Keep the selected theme for the current session.
  }
  onProfileSaved(me);
}

function navigate(destination) {
  pendingRecommendation.value = null;
  selectedListId.value = null;
  tab.value = destination;
}

function openCollection(id = null) {
  pendingRecommendation.value = null;
  selectedListId.value = id;
  tab.value = "lists";
}

function onProfileSaved(me) {
  user.value = me;
  flash("Сохранено");
}

async function load() {
  const stamp = ++session;
  loadError.value = "";
  try {
    const unseenPromise = api.feedUnseen().then(
      (rows) => ({ ok: true, rows }),
      () => ({ ok: false, rows: [] }),
    );
    const friendsPromise = api.friends().then(
      (rows) => ({ ok: true, rows }),
      () => ({ ok: false, rows: [] }),
    );
    const [cfg, me, feedResponse, myLists, unseenResult, friendsResult] = await Promise.all([
      api.config(),
      api.me(),
      api.feedWithTiming(),
      api.lists(),
      unseenPromise,
      friendsPromise,
    ]);
    if (stamp !== session) return;
    feedServerMs = feedResponse.serverMs;
    config.value = cfg;
    user.value = me;
    feed.value = feedResponse.data;
    lists.value = myLists;
    if (unseenResult.ok) absorbSeen(feedResponse.data, unseenResult.rows);
    else flash("Не удалось отличить непросмотренные посты");
    if (friendsResult.ok) friendOptions.value = friendsResult.rows;
    else flash("Не удалось загрузить друзей");
    await refreshNotes();
    if (stamp !== session) return;
  } catch (e) {
    if (stamp !== session) return;
    if (e instanceof ApiError && e.status === 401) logout();
    else loadError.value = `Не удалось загрузить данные: ${e.message}`;
  }
}

async function onMapRendered(markers) {
  openedMap.value = true;
  if (measured) return;
  measured = true;
  if (!measureThisLoad) return;
  const sample = measureFirstRender(markers, feedServerMs);
  lastPerf.value = sample;
  if (getSeries()) {
    await api.sendPerf(sample).catch(() => flash("Замер не сохранён на сервере"));
  }
}

async function onLoggedIn(token) {
  setToken(token);
  await load();
  if (getToken()) startPoll();
}

function markDeciding(id, busy) {
  const next = new Set(deciding.value);
  if (busy) next.add(id);
  else next.delete(id);
  deciding.value = next;
}

async function onProfileAnswer({ username, accept }) {
  if (profileAnswer.value || !username) return;
  profileAnswer.value = username;
  try {
    let request = requests.value.find((row) => row.username === username);
    if (!request) {
      const stamp = session;
      const epoch = requestEpoch;
      const rows = await api.friendRequests();
      if (stamp !== session || !getToken() || epoch !== requestEpoch) return;
      requests.value = rows;
      request = rows.find((row) => row.username === username);
    }
    if (!request) {
      flash("Заявка не найдена");
      profileReload.value += 1;
      return;
    }
    await decideRequest(request, accept);
  } finally {
    if (profileAnswer.value === username) profileAnswer.value = "";
  }
}

async function decideRequest(request, accept) {
  if (deciding.value.has(request.id)) return;
  markDeciding(request.id, true);
  requestEpoch += 1;
  try {
    if (accept) await api.acceptFriendRequest(request.id);
    else await api.rejectFriendRequest(request.id);
    requestEpoch += 1;
    requests.value = requests.value.filter((row) => row.id !== request.id);
    if (accept) {
      flash("Заявка принята");
      await Promise.all([loadFriendOptions(), refreshFeed(), refreshRequests(session, { quiet: true })]);
    } else {
      flash("Заявка отклонена");
      await refreshRequests(session, { quiet: true });
    }
  } catch (err) {
    requestEpoch += 1;
    flash(err.message);
    await refreshRequests(session, { quiet: true });
  } finally {
    markDeciding(request.id, false);
  }
}

function markOpening(id, busy) {
  const next = new Set(openingReplies.value);
  if (busy) next.add(id);
  else next.delete(id);
  openingReplies.value = next;
}

async function openReply(reply) {
  if (openingReplies.value.has(reply.id)) return;
  markOpening(reply.id, true);
  const stamp = session;
  replyEpoch += 1;
  try {
    await api.readFriendReply(reply.id);
    if (stamp !== session || !getToken()) return;
    replies.value = replies.value.filter((row) => row.id !== reply.id);
    openProfile(reply.public_id);
  } catch (err) {
    if (stamp !== session || !getToken()) return;
    flash(err.message);
  } finally {
    markOpening(reply.id, false);
    if (stamp === session && getToken()) {
      replyEpoch += 1;
      await refreshReplies(stamp, { quiet: true });
    }
  }
}

async function openNote(item) {
  try {
    const data = await api.readNotification(item.id);
    notes.value = data.items;
    unread.value = data.unread;
    const page = await api.recommendation(item.recommendation_id);
    markSeen(page);
    openRecommendation(page);
  } catch (e) {
    flash(e.message);
  }
}

function upsertList(updated) {
  lists.value = lists.value.map((l) => (l.id === updated.id ? updated : l));
}

function rememberSavedPost(places, item) {
  const saved = places.find((place) => place.id === item.place.id);
  if (!saved || !user.value) return;
  savedRecommendationIds.value.set(saved.item_id, item.id);
  writeSavedRecommendationIds(localStorage, user.value.public_id, savedRecommendationIds.value);
}

async function removeFromList(listId, itemId) {
  try {
    upsertList(await api.removeFromList(listId, itemId));
  } catch (e) {
    flash(e.message);
  }
}

function openListPicker(item) {
  pendingRecommendation.value = item;
  selectedListId.value = null;
  tab.value = "lists";
}

async function confirmListAdd(listId) {
  const item = pendingRecommendation.value;
  const stamp = session;
  const publicId = user.value?.public_id;
  if (!item || !publicId) return;
  try {
    const updated = await api.addToList(listId, item.place.id);
    if (stamp !== session) return;
    upsertList(updated);
    rememberSavedPost(updated.places, item);
    if (pendingRecommendation.value === item) pendingRecommendation.value = null;
    flash(`Сохранено в «${updated.title}»`);
  } catch (e) {
    if (stamp === session) flash(e.message);
  }
}

let savedOpenRequest = 0;
async function openSavedPlace(place) {
  const request = ++savedOpenRequest;
  const stamp = session;
  const stillHere = () => stamp === session && request === savedOpenRequest && tab.value === "lists";
  savedChoices.value = null;
  const remembered = savedRecommendationIds.value.get(place.item_id);
  try {
    if (remembered && !place.limited) {
      const item = await api.recommendation(remembered);
      if (!stillHere()) return;
      if (item.place.id === place.id && item.status !== "draft") {
        openRecommendation(item);
        return;
      }
    } else if (!place.limited && place.id != null) {
      const { data } = await api.feedWithTiming();
      if (!stillHere()) return;
      const candidates = savedRecommendationCandidates(place, data);
      if (candidates.length === 1) {
        rememberSavedPost([place], candidates[0]);
        openRecommendation(candidates[0]);
        return;
      }
      if (candidates.length > 1) {
        savedChoices.value = { itemId: place.item_id, items: candidates };
        return;
      }
    }
    if (stillHere()) flash("Рекомендация недоступна. Место можно открыть на карте.");
  } catch (e) {
    if (stillHere()) flash(e instanceof ApiError && e.status === 404
      ? "Рекомендация недоступна. Место можно открыть на карте."
      : e.message);
  }
}

function openSavedCandidate(item) {
  const itemId = savedChoices.value?.itemId;
  const place = lists.value.flatMap((list) => list.places).find((row) => row.item_id === itemId);
  if (!place || place.limited || place.id !== item.place.id) return;
  rememberSavedPost([place], item);
  openRecommendation(item);
}

async function renameList(listId, title) {
  try {
    upsertList(await api.renameList(listId, title));
  } catch (e) {
    flash(e.message);
  }
}

async function deleteList(listId) {
  try {
    await api.deleteList(listId);
    lists.value = lists.value.filter((row) => row.id !== listId);
  } catch (e) {
    flash(e.message);
  }
}

async function createList(title) {
  try {
    const created = await api.createList(title);
    if (!lists.value.some((l) => l.id === created.id)) lists.value = [...lists.value, created];
  } catch (e) {
    flash(e.message);
  }
}

function openProfile(publicId) {
  const insideProfile =
    tab.value === "profile" ||
    (tab.value === "recommendation" && openedFrom.value === "profile") ||
    (tab.value === "settings" && profileId.value);
  if (profileId.value === publicId) {
    if (!insideProfile) {
      profileReturn.value = tab.value;
      profileStack.value = [];
    }
    tab.value = "profile";
    return;
  }
  if (insideProfile && profileId.value) {
    profileStack.value = [...profileStack.value, profileId.value];
  } else {
    profileReturn.value = tab.value;
    profileStack.value = [];
  }
  profileId.value = publicId;
  tab.value = "profile";
}

function closeProfile() {
  const previous = profileStack.value.at(-1);
  if (previous) {
    profileStack.value = profileStack.value.slice(0, -1);
    profileId.value = previous;
    return;
  }
  tab.value = profileReturn.value || "feed";
}

const editOnOpen = ref(false);

function openRecommendation(item, editing = false) {
  editOnOpen.value = Boolean(editing && item.is_own);
  openedFrom.value = tab.value === "profile" ? "profile" : tab.value;
  opened.value = item;
  tab.value = "recommendation";
}

function closeRecommendation() {
  editOnOpen.value = false;
  tab.value = openedFrom.value || "feed";
}

function markSeen(item) {
  if (!item || item.is_own || seenIds.value.has(item.id)) return;
  const next = new Set(seenIds.value);
  next.add(item.id);
  seenIds.value = next;
}

function absorbSeen(rows, unseenRows) {
  const fresh = new Set(unseenRows.map((item) => item.id));
  const next = new Set(seenIds.value);
  for (const item of rows) {
    if (!item.is_own && !fresh.has(item.id)) next.add(item.id);
  }
  seenIds.value = next;
}

async function loadFriendOptions() {
  const stamp = session;
  try {
    const friends = await api.friends();
    if (stamp !== session) return;
    friendOptions.value = friends;
  } catch (e) {
    if (stamp !== session) return;
    flash(e.message);
  }
}

function replaceMapGroup(rows) {
  if (!mapGroup.value.length) return;
  const next = mapGroup.value.map((item) => rows.find((row) => row.id === item.id));
  mapGroup.value = next.every(Boolean) ? next : [];
}

function onMapGroups(groups) {
  if (!mapGroup.value.length) return;
  const match = matchingGroup(
    mapGroup.value,
    groups.map((items) => ({ items })),
  );
  mapGroup.value = match ? match.items : [];
}

watch(tab, (value) => {
  if (user.value) storeTab(sessionStorage, user.value.public_id, value);
  if (value !== "lists") {
    savedChoices.value = null;
    savedOpenRequest += 1;
  }
  if (value !== "map") focusedMapPlace.value = null;
  if (value === "add") openedAdd.value = true;
  if (value === "feed" || value === "map") loadFriendOptions();
  if (value !== "map") mapGroup.value = [];
});

watch(mapItems, (rows) => {
  if (!mapGroup.value.length) return;
  const ids = new Set(rows.map((item) => item.id));
  if (!mapGroup.value.every((item) => ids.has(item.id))) mapGroup.value = [];
});

function patchFeedFilters(patch) {
  feedLimit.value = feedPageSize;
  if (patch.scope) feedScope.value = patch.scope;
  if (patch.circle) feedCircle.value = patch.circle;
  if ("person" in patch) feedPerson.value = patch.person;
  if ("city" in patch) appliedCity.value = patch.city;
}

async function refreshFeed() {
  const stamp = session;
  try {
    const [response, myLists, unseenResult] = await Promise.all([
      api.feedWithTiming(),
      api.lists(),
      api.feedUnseen().then(
        (rows) => ({ ok: true, rows }),
        () => ({ ok: false, rows: [] }),
      ),
    ]);
    if (stamp !== session) return;
    feed.value = response.data;
    lists.value = myLists;
    if (unseenResult.ok) absorbSeen(response.data, unseenResult.rows);
    replaceMapGroup(shownFeed.value);
  } catch (e) {
    if (stamp !== session) return;
    flash(e.message);
  }
}

async function onLiked(item) {
  opened.value = item;
  feed.value = feed.value.map((row) => (row.id === item.id ? item : row));
  mapGroup.value = mapGroup.value.map((row) => (row.id === item.id ? item : row));
  try {
    lists.value = await api.lists();
  } catch (e) {
    flash(e.message);
  }
}

async function onDeleted(id) {
  feed.value = feed.value.filter((row) => row.id !== id);
  mapGroup.value = mapGroup.value.filter((row) => row.id !== id);
  if (opened.value?.id === id) opened.value = null;
  tab.value = "feed";
  try {
    lists.value = await api.lists();
  } catch (e) {
    flash(e.message);
  }
  flash("Рекомендация удалена");
}

function showOnMap(place) {
  mapCategory.value = "";
  focusedMapPlace.value = place;
  const visible = shownFeed.value.some((item) => place.id != null && item.place?.id === place.id);
  if (!visible) {
    feedScope.value = "all";
    feedCircle.value = "map";
    feedPerson.value = "";
    appliedCity.value = "";
  }
  mapGroup.value = [];
  focus.value = { ...place };
  tab.value = "map";
}

function onCreated(rec, { photoError, scheduled, collectionId }) {
  if (collectionId) {
    const stamp = session;
    api.lists().then((rows) => {
      if (stamp !== session) return;
      lists.value = rows;
      rememberSavedPost(rows.find((list) => list.id === collectionId)?.places ?? [], rec);
    }).catch(() => {});
  }
  if (rec.status === "draft") flash("Черновик сохранён");
  else if (scheduled) flash("Рекомендация запланирована");
  else flash("Рекомендация опубликована");
  if (photoError) flash(`Рекомендация сохранена. Не все фото загружены: ${photoError}`);
  if (rec.on_map && rec.status !== "draft") {
    feed.value = [rec, ...feed.value];
    showOnMap(rec.place);
  } else {
    navigate("map");
  }
}

function onStorage(event) {
  if (event.key !== TOKEN_KEY && event.key !== null) return;
  const next = readStoredToken(localStorage);
  if (next === sessionToken.value) return;
  sessionToken.value = next;
  if (!next) {
    logout();
    return;
  }
  load();
  startPoll();
}

onMounted(() => {
  window.addEventListener("storage", onStorage);
  if (getToken()) {
    load();
    startPoll();
  }
});

onUnmounted(() => {
  window.removeEventListener("storage", onStorage);
  clearInterval(poll);
  clearTimeout(noticeTimer);
});
</script>

<template>
  <LoginView v-if="screen === 'login'" @logged-in="onLoggedIn" />
  <div v-else-if="screen === 'error'" class="login">
    <p class="error">{{ loadError }}</p>
    <button class="primary" @click="load">Повторить</button>
  </div>
  <div v-else-if="screen === 'loading'" class="login"><p class="muted">Загрузка…</p></div>
  <div v-else class="app" :class="{ 'detail-screen': tab === 'recommendation' }">
    <header class="topbar">
      <button class="wordmark" type="button" aria-label="По Следу, карта" @click="navigate('map')">
        <span class="brand-mark"><Icon name="pin" /></span>
        по следу
      </button>
      <AppNav :active="tab" @navigate="navigate" />
      <div class="topbar-actions">
        <button class="topbar-control search-shortcut" type="button" aria-label="Поиск друзей" @click="navigate('search')">
          <Icon name="search" /><span>Поиск</span>
        </button>
        <button class="topbar-control bell" type="button" :aria-label="bellLabel(attention)" @click="navigate('notifications')">
          <Icon name="bell" />
          <span v-if="attention" class="bell-count">{{ attention }}</span>
        </button>
        <button
          class="header-avatar"
          type="button"
          :class="{ active: tab === 'profile' && profileId === user.public_id }"
          :aria-label="`Профиль: ${user.display_name}`"
          @click="openProfile(user.public_id)"
        >
          <img v-if="headerAvatar" :src="headerAvatar" alt="" />
          <span v-else>{{ user.display_name?.trim().charAt(0).toUpperCase() }}</span>
        </button>
      </div>
    </header>

    <main class="content">
      <section v-show="tab === 'map' || tab === 'feed'" class="browse" :class="{ 'browse-feed': tab === 'feed' }">
        <div v-if="tab === 'feed'" class="feed-heading">
          <h1>Лента</h1>
          <p class="page-intro">Свежие рекомендации друзей</p>
        </div>
        <FeedFilters
          :active="tab === 'map' || tab === 'feed'"
          :mode="tab"
          :category="mapCategory"
          :scope="feedScope"
          :circle="feedCircle"
          :person="feedPerson"
          :city="appliedCity"
          :people="feedPeople"
          :summary="feedSummary"
          :empty="feedEmptyKind"
          @category="mapCategory = $event; focusedMapPlace = null; mapGroup = []"
          @change="patchFeedFilters"
          @add="navigate('add')"
          @opened="focusedMapPlace = null; mapGroup = []"
        />
        <section v-show="tab === 'feed'" class="page feed-page" aria-label="Лента">
          <div class="feed-grid">
            <RecommendationCard
              v-for="item in tab === 'feed' ? feedPage : []"
              :key="item.id"
              :item="item"
              :lists="lists"
              show-map-button
              @to-list="openListPicker"
              @open="openRecommendation(item)"
              @edit="openRecommendation(item, true)"
              @open-author="openProfile"
              @show-on-map="showOnMap($event.place)"
            />
          </div>
          <button v-if="shownFeed.length > feedLimit" class="feed-more" type="button" @click="feedLimit += feedPageSize">
            Показать ещё
          </button>
        </section>

        <div v-show="tab === 'map'" class="map-page">
          <MapView
            v-if="tab === 'map' || openedMap"
            :items="mapItems"
            :selected="mapGroup"
            controls
            :config="config"
            :active="tab === 'map'"
            :focus="focus"
            @select="focusedMapPlace = null; mapGroup = $event"
            @groups="onMapGroups"
            @dismiss="focusedMapPlace = null; mapGroup = []"
            @rendered="onMapRendered"
          />
          <MapSheet
            v-if="tab === 'map'"
            overview
            :items="mapFocusItems"
            :lists="lists"
            @close="mapGroup = []"
            @open="openRecommendation"
            @edit="openRecommendation($event, true)"
            @open-author="openProfile"
            @to-list="openListPicker"
            @show-on-map="showOnMap($event.place)"
          />
        </div>

      </section>

      <section v-show="tab === 'notifications'" class="page">
        <h2>Уведомления</h2>
        <p v-if="!requests.length && !replies.length && !notes.length" class="muted">Уведомлений нет.</p>
        <template v-if="requests.length">
          <h3>Заявки в друзья</h3>
          <article v-for="request in requests" :key="request.id" class="card">
            <header class="card-head">
              <button class="link" @click="openProfile(request.public_id)">{{ request.display_name }}</button>
              <span class="muted small">@{{ request.username }}</span>
            </header>
            <div class="card-actions">
              <button class="primary" :disabled="deciding.has(request.id)" @click="decideRequest(request, true)">Принять</button>
              <button :disabled="deciding.has(request.id)" @click="decideRequest(request, false)">Отклонить</button>
            </div>
          </article>
        </template>
        <template v-if="replies.length">
          <h3 :class="{ 'split-title': requests.length }">Новые друзья</h3>
          <button
            v-for="reply in replies"
            :key="reply.id"
            class="note"
            :disabled="openingReplies.has(reply.id)"
            @click="openReply(reply)"
          >
            {{ replyTitle(reply) }}
          </button>
        </template>
        <template v-if="notes.length">
          <h3 :class="{ 'split-title': requests.length || replies.length }">Новые места</h3>
          <button v-for="item in notes" :key="item.id" class="note" @click="openNote(item)">
            {{ item.author_name }}: новая рекомендация «{{ item.place_name }}»
          </button>
        </template>
        <p v-if="requests.length && !notes.length" class="muted">Новых мест нет.</p>
      </section>

      <AddView v-if="openedAdd" v-show="tab === 'add'" :config="config" :lists="lists" :active="tab === 'add'" @created="onCreated" />

      <SearchView v-show="tab === 'search'" @open-profile="openProfile" />
      <ProfileView
        v-if="profileId"
        v-show="tab === 'profile'"
        :public-id="profileId"
        :available-posts="feed"
        :active="tab === 'profile'"
        :lists="lists"
        :config="config"
        :incoming="incomingNames"
        :answer-busy="profileAnswer !== ''"
        :profile-reload="profileReload"
        @answer="onProfileAnswer"
        @back="closeProfile"
        @open="openRecommendation"
        @edit="openRecommendation($event, true)"
        @open-profile="openProfile"
        @to-list="openListPicker"
        @settings="navigate('settings')"
        @collection="openCollection"
        @search="navigate('search')"
        @saved="onProfileSaved"
        @add="tab = 'add'"
        @managed="refreshFeed"
        @show-on-map="showOnMap($event.place)"
      />
      <RecommendationView
        v-if="opened && tab === 'recommendation'"
        :key="opened.id"
        :item="opened"
        :config="config"
        :lists="lists"
        :edit-on-open="editOnOpen"
        @back="closeRecommendation"
        @viewed="markSeen"
        @open-author="openProfile"
        @liked="onLiked"
        @deleted="onDeleted"
        @to-list="openListPicker"
      />
      <SettingsView
        v-show="tab === 'settings'"
        :user="user"
        :selected-theme="theme"
        @saved="onProfileSaved"
        @theme="saveTheme"
        @perf="perfOpen = true"
        @logout="logout"
      />

      <ListsView
        v-show="tab === 'lists'"
        :lists="lists"
        :pending="pendingPlace"
        :post-choices="savedChoices"
        :focused-id="selectedListId"
        :active="tab === 'lists'"
        @create="createList"
        @rename="renameList"
        @delete="deleteList"
        @add="confirmListAdd"
        @remove="removeFromList"
        @open-place="openSavedPlace"
        @open-post="openSavedCandidate"
        @show-on-map="showOnMap"
      />
    </main>

    <PerfPanel v-if="perfOpen" :last="lastPerf" @close="perfOpen = false" />
    <div v-if="notice" class="toast" role="status">{{ notice }}</div>

    <AppNav mobile :active="tab" @navigate="navigate" />
  </div>
</template>
