<script setup>
import { ref } from "vue";
import { api } from "../api.js";

const props = defineProps({
  page: { type: Object, required: true },
  visibility: { type: String, required: true },
});
const emit = defineEmits(["saved", "error"]);

const displayName = ref(props.page.display_name);
const surname = ref(props.page.surname);
const username = ref(props.page.username);
const bio = ref(props.page.bio);
const visibility = ref(props.visibility);
const busy = ref(false);

async function save() {
  emit("error", "");
  busy.value = true;
  try {
    const me = await api.updateMe({
      display_name: displayName.value.trim(),
      surname: surname.value.trim(),
      username: username.value.trim(),
      bio: bio.value,
      profile_visibility: visibility.value,
    });
    emit("saved", me);
  } catch (err) {
    emit("error", err.message);
  } finally {
    busy.value = false;
  }
}
</script>

<template>
  <form class="stack" @submit.prevent="save">
    <label>Имя <input v-model="displayName" maxlength="100" required /></label>
    <label>Фамилия <input v-model="surname" maxlength="100" /></label>
    <label>Юзертег <input v-model="username" autocapitalize="none" maxlength="50" required /></label>
    <label>О себе <textarea v-model="bio" maxlength="500" rows="3"></textarea></label>
    <label>
      Кто видит описание и фото
      <select v-model="visibility">
        <option value="everyone">Все пользователи</option>
        <option value="friends">Только друзья</option>
      </select>
    </label>
    <button class="primary" :disabled="busy">Сохранить</button>
  </form>
</template>
