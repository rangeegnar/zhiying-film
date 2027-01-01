window.__ModuleLoader__.load({
  id: 'dsh-ecnu-intro',
  factory(require) {
    const { createElement, useRef, useLayoutEffect, useState } = require('react')
    // Scope playback to this page, independent of session or workspace switches.
    let finished = false
    function Intro({ useSessions }) {
      const settled = useSessions(s => s.phase === 'ready' || !!s.error)
      const ready = useRef(settled)
      const host = useRef(null)
      const [hidden, hide] = useState(() => finished || window.matchMedia('(prefers-reduced-motion: reduce)').matches)
      useLayoutEffect(() => { ready.current = settled }, [settled])
      useLayoutEffect(() => {
        if (hidden) return
        const el = host.current
        let raf, timer, ended = false
        const listeners = new AbortController()
        const stop = () => {
          ended = true
          listeners.abort()
          cancelAnimationFrame(raf)
          clearTimeout(timer)
        }
        const close = () => {
          if (ended) return
          finished = true
          stop()
          el.removeAttribute('data-playing')
          el.style.display = 'none'
          hide(true)
        }
        const skip = event => {
          if (event.type === 'keydown' && (event.key !== 'Escape' || event.isComposing)) return
          event.preventDefault()
          event.stopImmediatePropagation()
          close()
        }
        el.addEventListener('click', skip, {signal: listeners.signal})
        window.addEventListener('keydown', skip, {capture: true, signal: listeners.signal})
        // Motion and data loading overlap. Never wait indefinitely for either.
        timer = setTimeout(close, LIMIT + 100)
        try {
          // Render above the shell's own stacking context. The host's first-run
          // notices stay untouched and become visible on normal exit.
          if (typeof el.showPopover === 'function' && !el.matches(':popover-open')) {
            el.setAttribute('popover', 'manual')
            el.showPopover()
          }
          const screen = el.shadowRoot || el.attachShadow({mode: 'open'})
          const draw = createIntro(screen)
          const start = performance.now()
          let exit = null
          const step = now => {
            try {
              const t = Math.max(0,now - start)
              if (exit == null && ((t >= SHOW && ready.current) || t >= LIMIT - FADE)) exit = t
              const fade = exit == null ? 0 : (t - exit) / FADE
              if (fade >= 1 || t >= LIMIT) { close(); return }
              draw(t)
              el.style.opacity = String(1 - fade * fade * (3 - 2 * fade))
              raf = requestAnimationFrame(step)
            } catch { close() }
          }
          step(start)
        } catch { close() }
        return stop
      }, [hidden])
      return hidden ? null : createElement('div', {
        ref: host, 'aria-hidden': true, 'data-playing': 'ecnu-zhiying',
        style: {
          position: 'fixed', inset: 0, margin: 0, padding: 0, border: 0, width: '100%', height: '100%', zIndex: 2147483600,
          pointerEvents: 'auto', userSelect: 'none', overflow: 'hidden',
          background: 'var(--dsw-alias-bg-base, #fff)', isolation: 'isolate'
        }
      })
    }
    return {
      inject: ['slots'],
      apply(ctx) {
        ctx.slots.inject('shell.overlay', () => ctx.slots.register({
          name: 'shell.overlay', id: 'ecnu-zhiying-intro', order: 999
        }, Intro))
      }
    }
  }
})
