export type ShellUpdateStatus = 'idle' | 'waiting' | 'checking' | 'blocked' | 'reload-ready'

/** Per-tab consent and an editor lease shared with the waiting worker. */
export function createShellUpdates(reload: () => void) {
  let serviceWorkers: ServiceWorkerContainer | undefined
  let registration: ServiceWorkerRegistration | undefined
  let previousController: ServiceWorker | null = null
  let requested: ServiceWorker | null = null
  let reservedBy: ServiceWorker | null = null
  let editors = 0
  let phase: ShellUpdateStatus = 'idle'
  let snapshot: { status: ShellUpdateStatus; editorOpen: boolean } = { status: phase, editorOpen: false }
  let reloaded = false
  const listeners = new Set<() => void>()

  function publish(status = phase) {
    phase = status
    if (snapshot.status === status && snapshot.editorOpen === (editors > 0)) return
    snapshot = { status, editorOpen: editors > 0 }
    listeners.forEach((listener) => listener())
  }

  function reloadOnce() {
    if (reloaded || editors) return
    reloaded = true
    reload()
  }

  function inspect() {
    if (registration?.waiting && serviceWorkers?.controller && phase !== 'checking' && phase !== 'blocked') publish('waiting')
  }

  function onControllerChange() {
    const controller = serviceWorkers?.controller ?? null
    if (controller && controller === requested && !editors) {
      requested = null
      reservedBy = null
      reloadOnce()
    } else if (controller && previousController && controller !== previousController) {
      requested = null
      reservedBy = null
      publish('reload-ready')
    }
    previousController = controller
  }

  function onMessage(event: MessageEvent) {
    const worker = registration?.waiting
    if (event.data?.type === 'update-prepare') {
      const reply = event.ports[0]
      if (!reply || !worker || event.source !== worker) return
      const ready = editors === 0
      if (ready) reservedBy = worker
      reply.postMessage(ready)
      reply.close()
    }
    if (event.data?.type === 'update-deferred' && requested && event.source === requested) {
      requested = null
      publish('blocked')
    }
    if (event.data?.type === 'update-cancelled') {
      if (reservedBy && event.source === reservedBy) reservedBy = null
      if (requested && event.source === requested) {
        requested = null
        publish(registration?.waiting ? 'blocked' : 'idle')
      }
    }
  }

  return {
    start(container: ServiceWorkerContainer, installed: ServiceWorkerRegistration) {
      serviceWorkers = container
      registration = installed
      previousController = container.controller
      container.addEventListener('controllerchange', onControllerChange)
      container.addEventListener('message', onMessage)
      installed.addEventListener('updatefound', () => {
        installed.installing?.addEventListener('statechange', inspect)
      })
      installed.installing?.addEventListener('statechange', inspect)
      inspect()
    },
    snapshot: () => snapshot,
    subscribe(listener: () => void) {
      listeners.add(listener)
      return () => { listeners.delete(listener) }
    },
    beginEditing() {
      if (reservedBy?.state === 'redundant') reservedBy = null
      if (requested || reservedBy || reloaded) return null
      editors++
      publish()
      let open = true
      return () => {
        if (!open) return
        open = false
        editors--
        publish()
      }
    },
    accept() {
      if (editors || requested || reloaded) return
      if (phase === 'reload-ready') {
        reloadOnce()
        return
      }
      const worker = registration?.waiting
      if (worker) {
        requested = worker
        publish('checking')
        try {
          worker.postMessage({ type: 'update-and-reload' })
        } catch {
          requested = null
          publish('blocked')
        }
      }
    },
  }
}

export const shellUpdates = createShellUpdates(() => window.location.reload())
