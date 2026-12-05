<script setup>
import Icon from "./Icon.vue";

defineProps({
  active: { type: String, required: true },
  mobile: { type: Boolean, default: false },
});
const emit = defineEmits(["navigate"]);
const desktopTabs = [
  { id: "map", label: "Карта", icon: "pin" },
  { id: "feed", label: "Лента", icon: "feed" },
  { id: "lists", label: "Избранное", icon: "bookmark" },
  { id: "add", label: "Добавить", icon: "add" },
];
const mobileTabs = [desktopTabs[0], desktopTabs[1], desktopTabs[3], desktopTabs[2]];
</script>

<template>
  <nav :class="mobile ? 'tabbar' : 'desktop-nav'" aria-label="Разделы приложения">
    <button
      v-for="tab in mobile ? mobileTabs : desktopTabs"
      :key="tab.id"
      type="button"
      :class="{ active: active === tab.id, 'nav-add': tab.id === 'add' }"
      :aria-current="active === tab.id ? 'page' : undefined"
      @click="emit('navigate', tab.id)"
    >
      <span class="nav-icon"><Icon :name="tab.icon" /></span>
      <span>{{ tab.label }}</span>
    </button>
  </nav>
</template>
