'use strict'
// DSH reads plugin metadata synchronously on the same Host loop as sessions.
// Let the initial API burst settle first. Only the wait is shared: no cached
// responses, merged requests or changes to the authentication boundary.
module.exports = function startupRequests(send) {
  const quietMs = 250, maxMs = 2000
  const opened = Promise.withResolvers()
  let sawSessionList = false, active = 0, done = false, quiet, deadline

  function release() {
    done = true
    clearTimeout(quiet)
    clearTimeout(deadline)
    opened.resolve()
  }
  return async function fetchHost(url, options) {
    if (done) return send(url, options)
    const {pathname, search} = new URL(url)
    if (!pathname.startsWith('/api/')) return send(url, options)
    deadline ??= setTimeout(release, maxMs)
    if (options.method === 'POST' && pathname === '/api/pluginInventory/list' && !search) {
      await opened.promise
      options.signal?.throwIfAborted()
      return send(url, options)
    }

    // A quiet gap before session discovery can just be frontend startup.
    // If the user opens a different screen, the single deadline still wins.
    if (pathname === '/api/session/list') sawSessionList = true
    clearTimeout(quiet)
    active++
    try {
      return await send(url, options)
    } finally {
      active--
      if (sawSessionList && !active && !done) quiet = setTimeout(release, quietMs)
    }
  }
}
