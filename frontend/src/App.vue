<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from "vue";
import { api, ApiError, getToken, sessionToken, setToken } from "./api.js";
import { bellCount, bellLabel, replyTitle } from "./bell.js";
import { feedEmpty, filterRecommendations, filterSummary, peopleDirectory } from "./feedList.js";
import { readStoredToken, screenFor, TOKEN_KEY } from "./session.js";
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

const TABS = [
  { id: "map", title: "Карта" },
  { id: "feed", title: "Лента" },
  { id: "add", title: "Добавить" },
  { id: "lists", title: "Избранное" },
];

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
const shownFeed = computed(() => filterRecommendations(feed.value, feedQuery.value));
const feedEmptyKind = computed(() => feedEmpty(feed.value, feedQuery.value));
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
const profileId = ref("");
const profileReturn = ref("feed");
const profileStack = ref([]);
const openedFrom = ref("feed");
const mapGroup = ref([]);
const opened = ref(null);
const pendingPlace = ref(null);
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
let measured = false;
let poll = 0;
let requestEpoch = 0;
let replyEpoch = 0;

function flash(message) {
  notice.value = message;
  setTimeout(() => (notice.value = ""), 2500);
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
  pendingPlace.value = null;
  profileId.value = "";
  profileStack.value = [];
  tab.value = "map";
  lastPerf.value = null;
  notes.value = [];
  unread.value = 0;
  requests.value = [];
  replies.value = [];
  deciding.value = new Set();
  openingReplies.value = new Set();
  profileAnswer.value = "";
  clearInterval(poll);
  document.documentElement.dataset.theme = "dark";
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

watch(
  user,
  (value) => {
    document.documentElement.dataset.theme = value?.theme === "light" ? "light" : "dark";
  },
  { immediate: true },
);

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

async function saveToList(listId, placeId) {
  try {
    const updated = await api.addToList(listId, placeId);
    upsertList(updated);
    flash(`Сохранено в «${updated.title}»`);
    return true;
  } catch (e) {
    flash(e.message);
    return false;
  }
}

async function removeFromList(listId, itemId) {
  upsertList(await api.removeFromList(listId, itemId));
}

function openListPicker(place) {
  pendingPlace.value = place;
  tab.value = "lists";
}

async function confirmListAdd(listId) {
  if (!pendingPlace.value?.id) return;
  const saved = await saveToList(listId, pendingPlace.value.id);
  if (saved) pendingPlace.value = null;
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
  if (value === "feed" || value === "map") loadFriendOptions();
  if (value !== "map") mapGroup.value = [];
});

watch(shownFeed, (rows) => {
  if (!mapGroup.value.length) return;
  const ids = new Set(rows.map((item) => item.id));
  if (!mapGroup.value.every((item) => ids.has(item.id))) mapGroup.value = [];
});

function patchFeedFilters(patch) {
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
  const visible = shownFeed.value.some((item) => item.place?.id === place.id || (item.place?.lat === place.lat && item.place?.lon === place.lon));
  if (!visible) {
    feedScope.value = "all";
    feedCircle.value = "map";
    feedPerson.value = "";
    appliedCity.value = "";
  }
  mapGroup.value = [];
  focus.value = { lat: place.lat, lon: place.lon, at: Date.now() };
  tab.value = "map";
}

function onCreated(rec) {
  feed.value = [rec, ...feed.value];
  if (rec.status === "draft") flash("Черновик сохранён");
  else if (rec.publish_at && new Date(rec.publish_at) > new Date()) flash("Рекомендация запланирована");
  else flash("Рекомендация опубликована");
  showOnMap(rec.place);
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
});
</script>

<template>
  <LoginView v-if="screen === 'login'" @logged-in="onLoggedIn" />
  <div v-else-if="screen === 'error'" class="login">
    <p class="error">{{ loadError }}</p>
    <button class="primary" @click="load">Повторить</button>
  </div>
  <div v-else-if="screen === 'loading'" class="login"><p class="muted">Загрузка…</p></div>
  <div v-else class="app">
    <header class="topbar">
      <button class="icon bell" :aria-label="bellLabel(attention)" @click="tab = 'notifications'">
        <svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true">
          <path
            fill="currentColor"
            d="M12 3a5 5 0 0 0-5 5v2.1c0 .8-.3 1.6-.8 2.2L4.6 14.4A1 1 0 0 0 5.4 16h13.2a1 1 0 0 0 .8-1.6l-1.6-2.1a3.2 3.2 0 0 1-.8-2.2V8a5 5 0 0 0-5-5zm0 18a2.5 2.5 0 0 0 2.4-2h-4.8A2.5 2.5 0 0 0 12 21z"
          />
        </svg>
        <span v-if="attention" class="bell-count">{{ attention }}</span>
      </button>
      <strong>По Следу</strong>
      <button class="badge" @click="perfOpen = !perfOpen">
        {{ feed.length }} рек.
      </button>
      <span class="topbar-actions">
        <button class="link small" @click="tab = 'search'">Поиск</button>
        <button class="link small" @click="openProfile(user.public_id)">{{ user.display_name }}</button>
        <button class="link small" @click="logout">выйти</button>
      </span>
    </header>

    <main class="content">
      <section v-show="tab === 'map' || tab === 'feed'" class="browse">
        <div v-show="tab === 'map'" class="map-page">
          <MapView
            :items="shownFeed"
            :config="config"
            :active="tab === 'map'"
            :focus="focus"
            @select="mapGroup = $event"
            @groups="onMapGroups"
            @dismiss="mapGroup = []"
            @rendered="onMapRendered"
          />
          <MapSheet
            v-if="tab === 'map' && mapGroup.length"
            :items="mapGroup"
            :lists="lists"
            @close="mapGroup = []"
            @open="openRecommendation"
            @edit="openRecommendation($event, true)"
            @open-author="openProfile"
            @to-list="openListPicker"
            @show-on-map="showOnMap($event.place)"
          />
        </div>

        <section v-show="tab === 'feed'" class="page" aria-label="Лента">
          <template v-if="tab === 'feed'">
            <RecommendationCard
              v-for="item in shownFeed"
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
          </template>
        </section>
        <FeedFilters
          :scope="feedScope"
          :circle="feedCircle"
          :person="feedPerson"
          :city="appliedCity"
          :people="feedPeople"
          :summary="feedSummary"
          :empty="feedEmptyKind"
          @change="patchFeedFilters"
          @add="tab = 'add'"
          @opened="mapGroup = []"
        />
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

      <AddView v-show="tab === 'add'" :config="config" :lists="lists" :active="tab === 'add'" @created="onCreated" />

      <SearchView v-show="tab === 'search'" @open-profile="openProfile" />
      <ProfileView
        v-if="profileId"
        v-show="tab === 'profile'"
        :public-id="profileId"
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
        @settings="tab = 'settings'"
        @saved="onProfileSaved"
        @add="tab = 'add'"
        @managed="refreshFeed"
        @show-on-map="showOnMap($event.place)"
      />
      <RecommendationView
        v-if="opened"
        :key="opened.id"
        v-show="tab === 'recommendation'"
        :item="opened"
        :lists="lists"
        :edit-on-open="editOnOpen"
        @back="closeRecommendation"
        @viewed="markSeen"
        @open-author="openProfile"
        @liked="onLiked"
        @deleted="onDeleted"
        @to-list="openListPicker"
      />
      <SettingsView v-show="tab === 'settings'" :user="user" @saved="onProfileSaved" />

      <ListsView
        v-show="tab === 'lists'"
        :lists="lists"
        :pending="pendingPlace"
        @create="createList"
        @rename="renameList"
        @delete="deleteList"
        @add="confirmListAdd"
        @remove="removeFromList"
        @show-on-map="showOnMap"
      />
    </main>

    <PerfPanel v-if="perfOpen" :last="lastPerf" @close="perfOpen = false" />
    <div v-if="notice" class="toast">{{ notice }}</div>

    <nav class="tabbar">
      <button v-for="t in TABS" :key="t.id" :class="{ active: tab === t.id }" @click="tab = t.id">
        {{ t.title }}
      </button>
    </nav>
  </div>
</template>
