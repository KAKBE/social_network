<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import RecommendationCard from "./RecommendationCard.vue";

const props = defineProps({
  items: { type: Array, required: true },
  lists: { type: Array, required: true },
});
const emit = defineEmits(["close", "open", "edit", "open-author", "to-list", "show-on-map"]);

const full = ref(false);
const sheet = ref(null);
const own = computed(() => props.items.filter((item) => item.is_own));
const others = computed(() => props.items.filter((item) => !item.is_own));
let previousFocus = null;
let stopDrag = () => {};

function onKey(event) {
  if (event.key === "Escape") emit("close");
}

function onHandleDown(event) {
  event.preventDefault();
  const startY = event.clientY;
  const startFull = full.value;
  let delta = 0;

  function move(next) {
    delta = next.clientY - startY;
  }

  function end() {
    stopDrag();
    if (Math.abs(delta) < 8) {
      full.value = !startFull;
      return;
    }
    if (delta < -48 && !startFull) full.value = true;
    else if (delta > 48 && startFull) full.value = false;
    else if (delta > 72 && !startFull) emit("close");
  }

  stopDrag = () => {
    window.removeEventListener("pointermove", move);
    window.removeEventListener("pointerup", end);
    window.removeEventListener("pointercancel", end);
    stopDrag = () => {};
  };
  window.addEventListener("pointermove", move);
  window.addEventListener("pointerup", end);
  window.addEventListener("pointercancel", end);
}

onMounted(() => {
  previousFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null;
  sheet.value?.focus();
  document.addEventListener("keydown", onKey);
});
onBeforeUnmount(() => {
  stopDrag();
  document.removeEventListener("keydown", onKey);
  previousFocus?.focus();
});
</script>

<template>
  <Teleport to="body">
    <div class="map-sheet-layer" :class="{ full }">
      <button class="map-sheet-backdrop" type="button" aria-label="Закрыть" @click="emit('close')"></button>
      <section
        ref="sheet"
        class="map-sheet"
        :class="{ full }"
        role="dialog"
        aria-modal="true"
        aria-label="Места на карте"
        tabindex="-1"
      >
        <button
          class="map-sheet-handle"
          type="button"
          :aria-expanded="full"
          :aria-label="full ? 'Свернуть список' : 'Развернуть список'"
          @pointerdown="onHandleDown"
        >
          <span></span>
        </button>
        <div class="map-sheet-body">
          <section v-if="own.length">
            <h2>Ваши</h2>
            <RecommendationCard
              v-for="item in own"
              :key="item.id"
              :item="item"
              :lists="lists"
              show-map-button
              @open="emit('open', item)"
              @edit="emit('edit', item)"
              @open-author="emit('open-author', $event)"
              @to-list="emit('to-list', $event)"
              @show-on-map="emit('show-on-map', $event)"
            />
          </section>
          <section v-if="others.length">
            <h2>Друзей</h2>
            <RecommendationCard
              v-for="item in others"
              :key="item.id"
              :item="item"
              :lists="lists"
              show-map-button
              @open="emit('open', item)"
              @edit="emit('edit', item)"
              @open-author="emit('open-author', $event)"
              @to-list="emit('to-list', $event)"
              @show-on-map="emit('show-on-map', $event)"
            />
          </section>
        </div>
      </section>
    </div>
  </Teleport>
</template>
