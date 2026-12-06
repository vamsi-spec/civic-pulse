import { load } from './api'

export const getWardsGeo = () => load('wards.geojson')

export async function getWards() {
  const geo = await getWardsGeo()
  return geo.features.map((f) => f.properties)
}
