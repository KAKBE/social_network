<script setup>
import { computed, ref } from "vue";
import { filterPeople, friendStatus, mutualLabel, personLetter, personTitle } from "../people.js";

const props = defineProps({
  kind: { type: String, required: true },
  owner: { type: String, required: true },
  people: { type: Array, required: true },
  faces: { type: Object, required: true },
  busy: { type: Boolean, default: false },
  error: { type: String, default: "" },
});
const emit = defineEmits(["open", "add"]);

const query = ref("");
const shown = computed(() => filterPeople(props.people, query.value));
</script>

<template>
  <h2>{{ kind === "mutual" ? "Общие друзья" : "Друзья" }}</h2>
  <p class="muted">{{ owner }}</p>
  <label>Имя или username <input v-model="query" autocapitalize="none" maxlength="50" /></label>
  <p v-if="error" class="error">{{ error }}</p>
  <p v-else-if="busy" class="muted">Загрузка…</p>
  <p v-else-if="!people.length" class="muted">{{ kind === "mutual" ? "Общих друзей нет." : "Друзей пока нет." }}</p>
  <p v-else-if="!shown.length" class="muted">Никого не нашли</p>
  <ul v-else class="friend-list">
    <li v-for="person in shown" :key="person.public_id" class="friend-row">
      <button type="button" class="friend-open" @click="emit('open', person.public_id)">
        <img v-if="faces[person.public_id]" class="avatar mini" :src="faces[person.public_id]" alt="" />
        <span v-else class="avatar-letter mini">{{ personLetter(person) }}</span>
        <span class="friend-main">
          <strong>{{ personTitle(person) }}</strong>
          <span class="muted">@{{ person.username }}</span>
          <span v-if="person.relation !== 'self'" class="muted">{{ mutualLabel(person.mutual_count) }}</span>
        </span>
      </button>
      <button v-if="person.relation === 'none'" type="button" class="friend-add" @click="emit('add', person)">Добавить</button>
      <span v-else class="friend-status">{{ friendStatus(person) }}</span>
    </li>
  </ul>
</template>
