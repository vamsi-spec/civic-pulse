// Point-in-polygon (ray casting). GeoJSON coordinates are [lng, lat].
function inside([lat, lng], ring) {
  let ok = false
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i], [xj, yj] = ring[j]
    if ((yi > lat) !== (yj > lat) && lng < ((xj - xi) * (lat - yi)) / (yj - yi) + xi) ok = !ok
  }
  return ok
}

export function findWard(wardsGeo, point) {
  const f = wardsGeo?.features.find((ft) => inside(point, ft.geometry.coordinates[0]))
  return f ? f.properties : null
}
