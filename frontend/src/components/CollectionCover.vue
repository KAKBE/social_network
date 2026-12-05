<script setup>
import { computed, ref, watch } from "vue";
import { api } from "../api.js";
import Icon from "./Icon.vue";

const props = defineProps({
  collection: { type: Object, required: true },
  postsByPlace: { type: Map, required: true },
});
const emit = defineEmits(["open"]);
const cover = computed(() => {
  for (const place of props.collection.places) {
    if (place.limited) continue;
    const post = props.postsByPlace.get(place.id);
    if (post?.photos?.length) return { post: post.id, photo: post.photos[0].id };
  }
  return null;
});
const image = ref("");
const numberFormat = new Intl.PluralRules("ru");
const count = computed(() => {
  const size = props.collection.places.length;
  const noun = { one: "место", few: "места", many: "мест", other: "места" }[numberFormat.select(size)];
  return `${size} ${noun}`;
});

watch(() => cover.value ? `${cover.value.post}:${cover.value.photo}` : "", async (_key, _old, onCleanup) => {
  const target = cover.value;
  image.value = "";
  if (!target) return;
  let url = "";
  let cancelled = false;
  onCleanup(() => {
    cancelled = true;
    if (url) URL.revokeObjectURL(url);
  });
  try {
    const blob = await api.recommendationPhotoBlob(target.post, target.photo);
    if (cancelled) return;
    url = URL.createObjectURL(blob);
    image.value = url;
  } catch {
    // A collection can outlive the recommendation that supplied its cover.
  }
}, { immediate: true });
</script>

<template>
  <button class="collection-cover" type="button" @click="emit('open', collection.id)">
    <img v-if="image" class="collection-image" :src="image" alt="" />
    <span class="cover-bookmark"><Icon name="bookmark" /></span>
    <span class="cover-caption"><strong>{{ collection.title }}</strong><small>{{ count }}</small></span>
  </button>
</template>
