/** Screen distance at which two markers can no longer be told apart. */
export const CLUSTER_DISTANCE = 36;

export function clusterKind(items) {
  const own = items.some((item) => item.is_own);
  const other = items.some((item) => !item.is_own);
  if (own && other) return "mixed";
  if (own) return "own";
  return "other";
}

export function placesLabel(count) {
  const mod10 = count % 10;
  const mod100 = count % 100;
  if (mod10 === 1 && mod100 !== 11) return `${count} место`;
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return `${count} места`;
  return `${count} мест`;
}

export function matchingGroup(current, groups) {
  if (!current.length) return null;
  const ids = new Set(current.map((item) => item.id));
  return (
    groups.find(
      (group) => group.items.length === ids.size && group.items.every((item) => ids.has(item.id)),
    ) ?? null
  );
}

export function clusterByDistance(points, distance = CLUSTER_DISTANCE) {
  const parent = points.map((_, index) => index);

  function find(index) {
    let cursor = index;
    while (parent[cursor] !== cursor) {
      parent[cursor] = parent[parent[cursor]];
      cursor = parent[cursor];
    }
    return cursor;
  }

  function unite(left, right) {
    const leftRoot = find(left);
    const rightRoot = find(right);
    if (leftRoot !== rightRoot) parent[rightRoot] = leftRoot;
  }

  const limit = distance * distance;
  for (let left = 0; left < points.length; left += 1) {
    for (let right = left + 1; right < points.length; right += 1) {
      const dx = points[left].x - points[right].x;
      const dy = points[left].y - points[right].y;
      if (dx * dx + dy * dy <= limit) unite(left, right);
    }
  }

  const groups = new Map();
  points.forEach((point, index) => {
    const root = find(index);
    const members = groups.get(root) ?? [];
    members.push(point);
    groups.set(root, members);
  });

  return [...groups.values()].map((members) => ({
    x: members.reduce((sum, point) => sum + point.x, 0) / members.length,
    y: members.reduce((sum, point) => sum + point.y, 0) / members.length,
    items: members.map((point) => point.item),
  }));
}
