import type { Coordinates } from './contracts'

export function bearingDistance(origin: Coordinates, destination: Coordinates) {
  const radians = Math.PI / 180
  const latitude = origin[1] * radians
  const targetLatitude = destination[1] * radians
  const deltaLongitude = (destination[0] - origin[0]) * radians
  const deltaLatitude = targetLatitude - latitude
  const chord = Math.sin(deltaLatitude / 2) ** 2
    + Math.cos(latitude) * Math.cos(targetLatitude) * Math.sin(deltaLongitude / 2) ** 2
  const distanceKm = 6371.0088 * 2 * Math.asin(Math.sqrt(Math.min(1, chord)))
  const east = Math.sin(deltaLongitude) * Math.cos(targetLatitude)
  const north = Math.cos(latitude) * Math.sin(targetLatitude)
    - Math.sin(latitude) * Math.cos(targetLatitude) * Math.cos(deltaLongitude)
  return { distanceKm, bearingDegrees: (Math.atan2(east, north) / radians + 360) % 360 }
}

export function projectMarket({ distanceKm, bearingDegrees }: ReturnType<typeof bearingDistance>, pixelsPerKm: number, centre: number) {
  const angle = bearingDegrees * Math.PI / 180
  return { x: centre + Math.sin(angle) * distanceKm * pixelsPerKm, y: centre - Math.cos(angle) * distanceKm * pixelsPerKm }
}

export function referenceRings(farthestKm: number): [number, number] {
  const outerKm = [30, 50, 100, 150].find((radius) => farthestKm <= radius)
    ?? Math.ceil(farthestKm / 50) * 50
  return [outerKm / 2, outerKm]
}
