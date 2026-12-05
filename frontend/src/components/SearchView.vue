<script setup>
import { ref } from "vue";
import { api } from "../api.js";

const emit = defineEmits(["open-profile"]);

const query = ref("");
const results = ref([]);
const error = ref("");
const busy = ref(false);
const searched = ref(false);

const relationText = {
  none: "",
  outgoing: "Заявка отправлена",
  incoming: "Хочет добавить вас",
  friend: "Уже в друзьях",
};

function personName(item) {
  return [item.display_name, item.surname].filter(Boolean).join(" ");
}

async function search() {
  error.value = "";
  const term = query.value.trim();
  if (!term) return;
  busy.value = true;
  try {
    results.value = await api.searchUsers(term);
    searched.value = true;
  } catch (err) {
    results.value = [];
    searched.value = false;
    error.value = err.message;
  } finally {
    busy.value = false;
  }
}

function markRelation(username, relation) {
  results.value = results.value.map((item) => (item.username === username ? { ...item, relation } : item));
}

function markClose(username, isClose) {
  results.value = results.value.map((item) => (item.username === username ? { ...item, is_close: isClose } : item));
}

async function setClose(username, isClose) {
  error.value = "";
  try {
    await api.setCloseFriend(username, isClose);
    markClose(username, isClose);
  } catch (err) {
    error.value = err.message;
  }
}

async function addFriend(username) {
  error.value = "";
  try {
    await api.sendFriendRequest(username);
    markRelation(username, "outgoing");
  } catch (err) {
    error.value = err.message;
  }
}

</script>

<template>
  <section class="page search-page">
    <h1>Поиск друзей</h1>
    <form class="stack" @submit.prevent="search">
      <label>Имя или username <input v-model="query" autocapitalize="none" maxlength="50" required /></label>
      <button class="primary" :disabled="busy">Найти</button>
    </form>
    <p v-if="error" class="error">{{ error }}</p>
    <p v-else-if="searched && !results.length" class="muted">Никого не нашли</p>

    <article v-for="item in results" :key="item.public_id" class="card">
      <header class="card-head">
        <button class="link" @click="emit('open-profile', item.public_id)">{{ personName(item) }}</button>
        <span class="muted small">@{{ item.username }}</span>
      </header>
      <p v-if="relationText[item.relation]" class="muted">{{ relationText[item.relation] }}</p>
      <button v-if="item.relation === 'none'" @click="addFriend(item.username)">Добавить в друзья</button>
      <button v-if="item.relation === 'friend'" @click="setClose(item.username, !item.is_close)">
        {{ item.is_close ? "Убрать из близких" : "В близкие друзья" }}
      </button>
    </article>
  </section>
</template>
