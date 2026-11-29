import { expect, it } from 'vitest'
import { bearingDistance, projectMarket } from './schematic'

it('places real coordinates by one shared radial scale with north up', () => {
  const north = bearingDistance([0, 0], [0, 1])
  const east = bearingDistance([0, 0], [2, 0])
  expect(north.distanceKm).toBeCloseTo(111.195, 3)
  expect(north.bearingDegrees).toBe(0)
  expect(east.distanceKm).toBeCloseTo(north.distanceKm * 2)
  expect(east.bearingDegrees).toBe(90)
  expect(projectMarket(north, .5, 180)).toEqual({ x: 180, y: 180 - north.distanceKm / 2 })
  expect(projectMarket(east, .5, 180).x).toBeCloseTo(180 + east.distanceKm / 2)
  expect(projectMarket(east, .5, 180).y).toBeCloseTo(180)
  expect(projectMarket(bearingDistance([75.91, 31.53], [75.91, 31.53]), 1, 180)).toEqual({ x: 180, y: 180 })
})
