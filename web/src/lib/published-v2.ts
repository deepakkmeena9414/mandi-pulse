// Compatibility entry for callers that opt into the full v2 reader.
export { loadAboutPointer, loadEntry, loadSelection, openPicker, recheckHealth, v2RawLimits, V2LoadError,
  watchReconnect } from './v2-comparison'
export type { V2Comparison, V2Entry, V2ErrorCode, V2Selection, V2SelectionSnapshot } from './v2-comparison'
export { listSavedGross, loadAnchors, loadGross, loadGrossIndex, loadHealth, loadHistory, loadPolygons,
  loadReleaseManifest, loadSavedGross, loadStateHealth } from './v2-details'
