<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from "vue";
import L from "leaflet";
import { afterPaint } from "../perf.js";
import { CLUSTER_DISTANCE, clusterByDistance, clusterKind, placesLabel } from "../mapClusters.js";

const props = defineProps({
  items: { type: Array, required: true },
  config: { type: Object, required: true },
  active: { type: Boolean, default: true },
  focus: { type: Object, default: null },
  embedded: { type: Boolean, default: false },
  fit: { type: Boolean, default: false },
});
const emit = defineEmits(["select", "groups", "dismiss", "rendered"]);

const container = ref(null);
const MOSCOW_CENTER = [55.751, 37.618];
let map = null;
let markersLayer = null;
let suppressZoomDraw = false;

function markerIcon(group) {
  const kind = clusterKind(group.items);
  const count = group.items.length;
  const clustered = count > 1;
  const size = clustered ? CLUSTER_DISTANCE : 22;
  return L.divIcon({
    className: "map-pin-wrap",
    html: `<div class="map-pin ${kind}${clustered ? " cluster" : ""}">${clustered ? `<span>${count}</span>` : ""}</div>`,
    iconSize: [size, size],
    iconAnchor: [size / 2, size / 2],
  });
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
      icon: markerIcon(group),
      keyboard: true,
      title: clustered ? placesLabel(count) : group.items[0].place.name,
    });
    marker.on("click", (event) => {
      L.DomEvent.stopPropagation(event);
      emit("select", group.items);
    });
    marker.on("add", () => {
      const element = marker.getElement();
      if (!element) return;
      element.setAttribute("role", "button");
      element.setAttribute("aria-label", clustered ? placesLabel(count) : group.items[0].place.name);
    });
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
  map = L.map(container.value, { zoomControl: false, attributionControl: false }).setView(MOSCOW_CENTER, 11);
  L.tileLayer(props.config.tile_url, { maxZoom: 19 }).addTo(map);
  markersLayer = L.layerGroup().addTo(map);
  map.on("click", () => emit("dismiss"));
  map.on("zoomend", () => {
    if (!suppressZoomDraw) drawMarkers(props.items);
  });
  drawMarkers(props.items);
  fitToItems(props.items);
  await afterPaint();
  emit("rendered", props.items.length);
});

onBeforeUnmount(() => map?.remove());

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

watch(
  () => props.focus,
  (focus) => focus && map?.setView([focus.lat, focus.lon], 15),
);
</script>

<template>
  <div ref="container" class="map" :class="{ embedded }"></div>
</template>
