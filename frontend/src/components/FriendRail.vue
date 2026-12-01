<script setup>
import { personLetter } from "../people.js";

defineProps({
  people: { type: Array, required: true },
  faces: { type: Object, required: true },
});
const emit = defineEmits(["open"]);
</script>

<template>
  <div class="friend-rail">
    <button v-for="person in people" :key="person.public_id" class="friend-chip" @click="emit('open', person.public_id)">
      <img v-if="faces[person.public_id]" class="avatar mini" :src="faces[person.public_id]" alt="" />
      <span v-else class="avatar-letter mini">{{ personLetter(person) }}</span>
      <span>{{ person.display_name }}</span>
    </button>
  </div>
</template>
