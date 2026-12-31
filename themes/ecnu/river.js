    // A cut-paper panorama drawn in a 720 × 165 plate. No random numbers:
    // willow leaves and stipple printing remain stable across session renders.
    function RiverPlate() {
      const h = require('react').createElement
      const ink = 'var(--zy-etch)',
        haze = 'var(--zy-mist)',
        page = 'var(--zy-page)'
      const red = 'var(--zy-red)',
        sun = 'var(--zy-sun)'
      const line = (d, stroke = ink, width = 1, extra) =>
        h('path', { d, fill: 'none', stroke, strokeWidth: width, ...extra })
      const form = (d, fill = ink, extra) => h('path', { d, fill, ...extra })
      const many = (n, fn) => Array.from({ length: n }, (_, i) => h('g', { key: i }, fn(i)))
      const rect = (x, y, width, height, fill = ink) => h('rect', { x, y, width, height, fill })
      const tree = (x, y, scale, tint) =>
        h(
          'g',
          { transform: 'translate(' + x + ',' + y + ') scale(' + scale + ')' },
          form(
            'M-2 -4 C-22 -4 -14 -18 -18 -24 C-20 -33 -14 -37 -11 -42 Q-8 -55 -3 -56 L2 -59 Q11 -58 12 -46 Q20 -38 16 -29 C25 -9 9 -3 -2 -4',
            tint,
          ),
          line('M0 0 L-1 -43 M-1 -12 L-10 -23 M-1 -19 L8 -34 M-1 -31 L-6 -38', page, 0.9),
          line('M-1 2 V-14', ink, 1.2),
        )
      const wing = (x, y, n, dir) =>
        h(
          'g',
          { transform: 'translate(' + x + ',' + y + ')' },
          rect(0, 0, n * 12 + 7, 28, page),
          form('M-4 0 l8 -7 h' + (n * 12 - 1) + ' l8 7 Z', ink),
          rect(0, 1, n * 12 + 7, 1),
          rect(0, 14, n * 12 + 7, 0.8),
          rect(dir === 1 ? 0 : n * 12 + 4, 0, 3, 28),
          many(n, (i) =>
            h(
              'g',
              null,
              rect(7 + i * 12, 5, 4, 7),
              rect(7 + i * 12, 17, 4, 8),
              line('M' + (13 + i * 12) + ' 4v22', haze, 0.7),
            ),
          ),
        )
      const willow = h(
        'g',
        { transform: 'translate(161 112)' },
        form(
          'M-14 1 Q-7 -7 -7 -27 C-5 -48 -14 -55 -32 -52 Q-17 -63 -8 -52 Q-1 -48 -2 -31 Q0 -51 6 -60 Q7 -78 -1 -80 L10 -76 L10 -67 Q22 -90 45 -83 C28 -81 15 -76 12 -57 Q32 -71 50 -60 C29 -66 15 -54 8 -38 Q1 -9 9 0 Z',
        ),
        line('M-4 -1 Q-1 -16 -4 -42 M1 -25 L6 -49 M8 -58 Q13 -70 29 -77', page, 0.8),
        many(32, (i) => {
          const x = -49 + 3.55 * i,
            peak = -63 - 20 * Math.sin(i * 0.116) + 4 * Math.cos(i * 1.76)
          const length = 21 + (27 * (1 + Math.sin(i * 4.8))) / 2
          const d = 7 + 4 * Math.sin(i * 1.67),
            side = x > 0 ? -1 : 1
          return h(
            'g',
            { transform: 'translate(' + x + ',' + peak + ')' },
            line(
              'M' + side * (Math.abs(x) * 0.64) + ' ' + (-peak - 61) + ' Q0 -13 0 3 T' + -d + ' ' + length,
              ink,
              0.76,
            ),
            many(9, (j) => {
              const u = j / 9,
                xx = u < 0.35 ? u * 2 : -d * (u - 0.35) * 1.47
              return form(
                'M' + xx + ' ' + u * length + ' q' + (j % 2 ? 3 : -3) + ' 3 -2 ' + (7 + (i % 5)) + ' Z',
                i % 4 ? haze : ink,
              )
            }),
          )
        }),
      )
      return h(
        'span',
        { className: 'zy-river', 'aria-hidden': true },
        h(
          'svg',
          { viewBox: '0 0 720 165', fill: 'none', strokeLinejoin: 'round', strokeLinecap: 'round' },
          h('circle', { cx: 402, cy: 63, r: 44, fill: sun }),
          line(
            'M36 65h65 M621 64h48 M66 79h36 M265 42h71 M310 35h45 M434 48h55 M449 45h18 M467 20h34 M434 39h27',
            haze,
            0.65,
          ),
          // Campus on the far bank
          ...[134, 190, 209, 235, 263, 282, 312, 334, 422, 438, 573, 590, 614, 632, 652].map((x, i) =>
            h('g', { key: x }, tree(x, 110, 0.33 + 0.31 * (1 + Math.sin(i * 2.4)) * 0.5, haze)),
          ),
          wing(429, 83, 6, -1),
          wing(524, 83, 5, 1),
          rect(496, 67, 35, 44, page),
          form('M490 67L513 52L537 67Z M497 68h33v2h-33Z'),
          line('M500 65 L513 56 L527 65 Z', page, 0.8),
          h('circle', { cx: 513.5, cy: 62.3, r: 1.75, fill: page }),
          rect(509, 48, 9, 6),
          form('M507 48l6 -7 7 7Z'),
          line('M513 45V35 M493 83h40 M493 86h40', ink, 1.2),
          many(5, (i) => rect(498 + i * 7, 71, 3, 11)),
          many(4, (i) => form('M' + (497 + i * 8.9) + ' 107v-13a3 4 0 0 1 6 0v13Z')),
          ...[84, 102, 122, 185, 223, 246, 455, 479, 552, 583, 609].map((x, i) =>
            h('g', { key: 't' + x }, tree(x, 111, 0.43 + 0.21 * Math.cos(i * 4.5), ink)),
          ),
          willow,
          tree(567, 110, 1, ink),
          tree(593, 110, 0.69, ink),
          tree(621, 110, 0.41, ink),
          form(
            'M28 113 Q67 112 89 106 L105 108 L124 105 Q154 104 170 108 L245 103 L246 114 Z M452 112 Q466 106 489 108 L541 105 Q600 108 640 111 L694 113Z',
          ),
          // The bridge and the page baseline share a single horizontal datum.
          form(
            'M212 108 Q268 104 299 90 Q352 66 406 90 Q437 104 494 108 L494 114 H436 C423 95 402 99 396 114 H389 C381 77 322 77 314 114 H307 C300 99 279 96 266 114 H212 Z',
            page,
            { stroke: ink, strokeWidth: 1.5 },
          ),
          form(
            'M217 108 Q268 105 299 90 Q352 66 406 90 Q437 104 494 108 L494 111 Q437 108 406 94 Q352 70 299 94 Q268 108 217 111Z',
          ),
          line(
            'M218 101Q265 97 297 83 Q352 59 408 83 Q440 97 487 101 M313 114 C320 75 383 75 390 114 M263 114 Q286 82 309 114 M394 114 Q417 82 440 114',
            ink,
            1.3,
          ),
          many(21, (i) => {
            const x = 222 + 13 * i
            const y = 101 - 30 * Math.exp(-(((x - 352) / 80) ** 2))
            return h('g', null, rect(x, y - 2, 1.6, 9), rect(x - 0.7, y - 2, 3, 1.1))
          }),
          many(2, (i) =>
            h(
              'g',
              { transform: 'translate(' + (i ? 411 : 293) + ',82)' },
              rect(-0.85, -16, 1.7, 11),
              line('M-3 -20h6l-1 5h-4Z M0 -23v3', ink, 1.3),
            ),
          ),
          line('M10 114H710 M183 116h110 M450 116h112', ink, 0.75),
          // Broken lines read as the reflection of the bridge, not a progress bar.
          line(
            'M62 119h92m12 0h108m34 0h8m70 0h10m34 0h89m25 0h118 M101 124h86m26 0h44m58 0h5m62 0h8m54 0h135 M153 129h68m98 0h12m43 0h9m72 0h57 M281 133h34m17 0h39m-21 4h8 M172 136h26m-13 4h9 M489 139h85m-42 4h29',
            haze,
            1,
          ),
          h(
            'g',
            { className: 'zy-glint' },
            line(
              'M335 116h39 M342 119h23 M329 123h43 M352 126h19 M379 139h59 M389 143h21 M404 147h22',
              sun,
              1.2,
            ),
          ),
          form(
            'M260 21q6 1 10 6q4 -7 15 -9q-11 5 -14 13Q266 24 260 21 M289 51q6 -1 11 3q3 -6 11 -8q-8 4 -10 11Q294 52 289 51 M217 11q4 0 8 3q2 -4 8 -5q-6 2 -8 7Z',
          ),
          h(
            'g',
            { className: 'zy-playhead' },
            line('M402 9v145', red, 1.2),
            form('M398 5h8v5l-4 4 -4 -4Z', red),
            rect(399, 153, 6, 1, red),
          ),
        ),
        
      )
    }


