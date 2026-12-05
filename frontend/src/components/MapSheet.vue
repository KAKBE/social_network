<script setup>
import { computed, ref, watch } from "vue";
import { categoryLabel } from "../categories.js";
import Icon from "./Icon.vue";
import RecommendationCard from "./RecommendationCard.vue";

const props = defineProps({
  items: { type: Array, required: true },
  lists: { type: Array, required: true },
  overview: { type: Boolean, default: false },
  ownProfile: { type: Boolean, default: false },
});
const emit = defineEmits(["close", "open", "edit", "open-author", "to-list", "show-on-map"]);
const full = ref(false);
const rail = ref(null);
const pageSize = 14;
const limit = ref(pageSize);
const featured = computed(() => props.items[0] ?? null);
const moreItems = computed(() => props.items.slice(1, limit.value));
const previewItems = computed(() => props.items.slice(0, 8));
const countLabel = computed(() => {
  const count = props.items.length;
  const forms = { one: "место", few: "места", many: "мест", other: "места" };
  return `${count} ${forms[new Intl.PluralRules("ru").select(count)]}`;
});
let drag = null;

watch(() => props.items[0]?.id, () => {
  limit.value = pageSize;
  if (rail.value) rail.value.scrollLeft = 0;
});

function startDrag(event) {
  if (!event.isPrimary || event.button !== 0) return;
  drag = { id: event.pointerId, y: event.clientY };
  event.currentTarget.setPointerCapture(event.pointerId);
}

function finishDrag(event) {
  if (drag?.id !== event.pointerId) return;
  const delta = event.clientY - drag.y;
  drag = null;
  if (delta < -32) full.value = true;
  else if (delta > 32) full.value = false;
  else if (Math.abs(delta) < 10) full.value = !full.value;
}

function escape() {
  if (full.value) full.value = false;
  else if (!props.overview) emit("close");
}
</script>

<template>
  <aside
    class="recommendation-drawer"
    :class="{ 'drawer-full': full, 'drawer-overview': overview }"
    :aria-label="ownProfile ? 'Мои места' : 'Места на карте'"
    @keydown.esc.stop="escape"
  >
    <button
      class="drawer-drag"
      type="button"
      :aria-expanded="full"
      :aria-label="full ? 'Свернуть список' : 'Развернуть список'"
      @pointerdown="startDrag"
      @pointerup="finishDrag"
      @pointercancel="drag = null"
      @click="(event) => { if (event.detail === 0) full = !full }"
    ><span></span></button>

    <header class="drawer-header">
      <div>
        <p v-if="overview && items[0]?.place.city" class="drawer-city"><Icon name="pin" />{{ items[0].place.city }}</p>
        <h2>
          <template v-if="ownProfile">Мои места</template>
          <template v-else>
            <span class="drawer-desktop-title">{{ overview ? "Места друзей" : "Места на карте" }}</span>
            <span class="drawer-mobile-title">Места на карте</span>
          </template>
        </h2>
        <p v-if="overview" class="drawer-intro">Выберите точку на карте или откройте место из списка.</p>
      </div>
      <span class="drawer-count">{{ countLabel }}</span>
      <button v-if="!overview" type="button" class="icon" aria-label="Закрыть" @click="emit('close')"><Icon name="x" /></button>
    </header>

    <div ref="rail" class="drawer-rail">
      <button v-for="item in previewItems" :key="item.id" class="place-teaser" type="button" @click="emit('open', item)">
        <span class="teaser-icon"><Icon :name="item.category === 'food' ? 'cup' : item.category === 'walk' ? 'leaf' : 'pin'" /></span>
        <span class="teaser-label">
          <strong>{{ item.place.name }}</strong>
          <small>{{ [categoryLabel(item.category), item.author?.display_name].filter(Boolean).join(" / ") }}</small>
        </span>
        <Icon name="next" />
      </button>
    </div>

    <div class="drawer-content">
      <RecommendationCard
        v-if="featured"
        :key="featured.id"
        :item="featured"
        :lists="lists"
        :show-map-button="!overview"
        @open="emit('open', featured)"
        @edit="emit('edit', featured)"
        @open-author="emit('open-author', $event)"
        @to-list="emit('to-list', $event)"
        @show-on-map="emit('show-on-map', $event)"
      />
      <h3 v-if="items.length > 1">Ещё на карте</h3>
      <button v-for="item in moreItems" :key="item.id" class="place-teaser" type="button" @click="emit('open', item)">
        <span class="teaser-icon"><Icon :name="item.category === 'food' ? 'cup' : item.category === 'walk' ? 'leaf' : 'pin'" /></span>
        <span class="teaser-label">
          <strong>{{ item.place.name }}</strong>
          <small>{{ [categoryLabel(item.category), item.author?.display_name].filter(Boolean).join(" / ") }}</small>
        </span>
        <Icon name="next" />
      </button>
      <button v-if="items.length > limit" class="drawer-more" type="button" @click="limit += pageSize">Показать ещё</button>
    </div>
  </aside>
</template>
