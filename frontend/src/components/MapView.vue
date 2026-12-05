<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from "vue";
import L from "leaflet";
import { afterPaint } from "../perf.js";
import Icon from "./Icon.vue";
import { CLUSTER_DISTANCE, clusterByDistance, clusterKind, placesLabel } from "../mapClusters.js";

const props = defineProps({
  items: { type: Array, required: true },
  config: { type: Object, required: true },
  active: { type: Boolean, default: true },
  focus: { type: Object, default: null },
  embedded: { type: Boolean, default: false },
  fit: { type: Boolean, default: false },
  controls: { type: Boolean, default: false },
  interactive: { type: Boolean, default: true },
  selected: { type: Array, default: () => [] },
});
const emit = defineEmits(["select", "groups", "dismiss", "rendered"]);

const container = ref(null);
const MOSCOW_CENTER = [55.751, 37.618];
let map = null;
let markersLayer = null;
let focusMarker = null;
let suppressZoomDraw = false;

const tileError = ref(false);
let tiles = null;
let tileLoaded = false;
let resize = null;

function markerIcon(group, zoom) {
  const count = group.items.length;
  const item = group.items[0];
  const clustered = count > 1;
  const selected = group.items.some((member) => props.selected.some((row) => row.id === member.id));
  const labeled = props.controls && !clustered && (selected || zoom >= 14);
  const el = document.createElement("span");
  el.className = `map-pin ${clusterKind(group.items)}${clustered ? " cluster" : ""}${labeled ? " labeled" : ""}${selected ? " selected" : ""}`;
  if (clustered || labeled) {
    const label = document.createElement("span");
    label.className = "marker-initial";
    label.textContent = clustered ? String(count) : item.author?.display_name?.trim().charAt(0).toUpperCase() || "•";
    el.append(label);
  }
  if (labeled) {
    const name = document.createElement("span");
    name.className = "marker-name";
    name.textContent = item.place.name;
    el.append(name);
  }
  const size = clustered ? CLUSTER_DISTANCE : labeled ? 32 : 22;
  return L.divIcon({ className: "map-pin-wrap", html: el, iconSize: [size, size], iconAnchor: [size / 2, size / 2] });
}

function syncSelected() {
  markersLayer?.eachLayer((marker) => {
    marker.setIcon(markerIcon(marker.recommendations, map.getZoom()));
    labelMarker(marker);
  });
}

function labelMarker(marker) {
  const el = marker.getElement();
  if (!el) return;
  el.setAttribute("role", "button");
  el.setAttribute("aria-label", marker.options.title);
  el.setAttribute("aria-pressed", String(marker.recommendations.items.some((item) => props.selected.some((row) => row.id === item.id))));
}

function resetView() {
  focusMarker?.remove();
  focusMarker = null;
  map?.setView(MOSCOW_CENTER, props.controls ? 13 : 11);
}

function reloadTiles() {
  tileError.value = false;
  tileLoaded = false;
  tiles?.redraw();
}

function drawMarkers(items) {
  if (!map || !markersLayer) return;
  markersLayer.clearLayers();
  const zoom = map.getZoom();
  const points = items.map((item) => {
    const point = map.project([item.place.lat, item.place.lon], zoom);
    return { x: point.x, y: point.y, item };
  });
  const groups = clusterByDistance(points, CLUSTER_DISTANCE);
  for (const group of groups) {
    const count = group.items.length;
    const clustered = count > 1;
    const marker = L.marker(map.unproject([group.x, group.y], zoom), {
      icon: markerIcon(group, zoom),
      keyboard: props.interactive,
      interactive: props.interactive,
      title: clustered ? placesLabel(count) : group.items[0].place.name,
    });
    marker.on("click", (event) => {
      L.DomEvent.stopPropagation(event);
      emit("select", group.items);
    });
    marker.recommendations = group;
    marker.on("add", () => labelMarker(marker));
    marker.addTo(markersLayer);
  }
  emit(
    "groups",
    groups.map((group) => group.items),
  );
}

function fitToItems(items) {
  if (!props.fit || !map || !items.length) return;
  suppressZoomDraw = true;
  map.fitBounds(
    L.latLngBounds(items.map((item) => [item.place.lat, item.place.lon])).pad(0.25),
    { maxZoom: 15, animate: false },
  );
  suppressZoomDraw = false;
  drawMarkers(items);
}

onMounted(async () => {
  map = L.map(container.value, {
    zoomControl: false,
    attributionControl: Boolean(props.config.tile_attribution),
    dragging: props.interactive,
    touchZoom: props.interactive,
    doubleClickZoom: props.interactive,
    scrollWheelZoom: props.interactive,
    keyboard: props.interactive,
  });
  resetView();
  if (map.attributionControl) map.attributionControl.setPrefix(false);
  tiles = L.tileLayer(props.config.tile_url, { maxZoom: 19, attribution: props.config.tile_attribution });
  tiles.on("tileload", () => {
    tileLoaded = true;
    tileError.value = false;
  });
  tiles.on("load", () => {
    if (!tileLoaded) tileError.value = true;
  });
  tiles.addTo(map);
  resize = new ResizeObserver(() => {
    if (props.active) map?.invalidateSize();
  });
  resize.observe(container.value);
  markersLayer = L.layerGroup().addTo(map);
  map.on("click", () => emit("dismiss"));
  map.on("zoomend", () => {
    if (!suppressZoomDraw) drawMarkers(props.items);
  });
  drawMarkers(props.items);
  fitToItems(props.items);
  focusPlace(props.focus);
  await afterPaint();
  emit("rendered", props.items.length);
});

onBeforeUnmount(() => {
  resize?.disconnect();
  map?.remove();
});
watch(() => props.selected, syncSelected);

watch(
  () => props.items,
  (items) => {
    drawMarkers(items);
    fitToItems(items);
  },
);

watch(
  () => props.active,
  (active) => {
    if (!active || !map) return;
    setTimeout(() => {
      map.invalidateSize();
      drawMarkers(props.items);
    }, 0);
  },
);

function focusPlace(focus) {
  if (!map || !focus || !Number.isFinite(focus.lat) || !Number.isFinite(focus.lon)) return;
  const point = [focus.lat, focus.lon];
  map.setView(point, 15);
  focusMarker?.remove();
  focusMarker = L.circleMarker(point, {
    radius: 11,
    color: "#304b20",
    fillColor: "#c6f135",
    fillOpacity: 0.65,
    weight: 2,
    interactive: false,
  }).addTo(map);
}

watch(() => props.focus, focusPlace);
</script>

<template>
  <div class="map" :class="{ embedded }">
    <div ref="container" class="map-canvas" aria-label="Карта мест"></div>
    <div v-if="controls" class="map-controls">
      <div class="map-zoom">
        <button type="button" class="map-tool" aria-label="Приблизить" @click="map?.zoomIn()"><Icon name="add" /></button>
        <button type="button" class="map-tool" aria-label="Отдалить" @click="map?.zoomOut()"><Icon name="minus" /></button>
      </div>
      <button type="button" class="map-tool" aria-label="Вернуться к центру Москвы" @click="resetView"><Icon name="loc" /></button>
    </div>
    <button v-if="tileError && controls" type="button" class="map-tile-error" @click="reloadTiles">
      Подложка не загрузилась. Повторить
    </button>
  </div>
</template>
