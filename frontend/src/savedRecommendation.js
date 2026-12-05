export function savedRecommendationCandidates(place, recommendations) {
  if (place.limited || place.id == null) return [];
  return recommendations.filter((item) => item.place.id === place.id && item.status !== "draft");
}

export function readSavedRecommendationIds(storage, publicId) {
  try {
    return new Map(JSON.parse(storage.getItem(`posledu.saved-posts.${publicId}`) || "[]"));
  } catch {
    return new Map();
  }
}

export function writeSavedRecommendationIds(storage, publicId, ids) {
  try {
    storage.setItem(`posledu.saved-posts.${publicId}`, JSON.stringify([...ids]));
  } catch {
    // A failed local write does not affect the saved place.
  }
}
