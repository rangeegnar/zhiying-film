// All poses use elapsed time, so slow frames and background tabs never delay entry.
const SHOW = 2790, FADE = 270, LIMIT = 5400
const unit = x => Math.max(0,Math.min(1,x))
const smooth = (t,a,b) => {const f=unit((t-a)/(b-a));return f*f*(3-2*f)}
const out = (t,a,b) => 1-(1-unit((t-a)/(b-a)))**3
function createIntro(root) {
  // The signature is drawn as outlines to keep the same proportions on all systems.
  const letterE = 'M0 0H102V22H28V42H88V62H28V84H102V106H0Z'
  const letters = [letterE,
    'M151 0H222V23H155C145 23 141 28 141 38V68C141 79 146 83 156 83H222V106H151C124 106 113 96 113 72V34C113 12 125 0 151 0Z',
    'M237 106V0H270L328 70V0H354V106H322L263 35V106Z',
    'M371 0H399V68Q399 83 415 83H440Q456 83 456 68V0H484V71Q484 106 448 106H407Q371 106 371 71Z']
  const letters2 = ['M0 0H18L0 24H18','M0 0V24M18 0V24M0 12H18','M9 0V24','M0 0L9 12L18 0M9 12V24','M9 0V24','M0 24V0L18 24V0','M18 3Q16 0 11 0H7Q0 0 0 7V17Q0 24 7 24H11Q18 24 18 17V13H10']
  const sparks = Array.from({length:32},(_,i)=>{
    const a=i*2.39996, r=176+(i*17.3)%105
    return `<circle cx="${Math.cos(a)*r}" cy="${Math.sin(a)*r}" r="${.55+i%4*.39}" fill="${i%3?'#ffe5ab':'#ef465c'}" opacity="${.25+i%6*.1}"/>`
  }).join('')
  const ticks=Array.from({length:72},(_,i)=>`<path transform="rotate(${i*5})" d="M0 -218v${i%9?5:12}" opacity="${i%9?.32:.9}"/>`).join('')
  const streaks = Array.from({length:18},(_,i)=>`<path d="M${-260+(i*67)%460} ${50+i*7}h${48+(i*47)%390}" stroke="${i%4?'#e92b4a':'#ffb165'}" opacity="${.08+(i%5)*.07}"/>`).join('')
  const star = 'M0-26C1-3 4-1 26 0C4 1 1 3 0 26C-1 3-4 1-26 0C-4-1-1-3 0-26'
  root.innerHTML=`<style>
    :host{display:block}
    .ec-stage{position:absolute;inset:0;overflow:hidden}
    .ec-stage svg{display:block;width:100%;height:100%;overflow:visible}
    .ec-stage path{vector-effect:none}
    .ec-stage image{pointer-events:none}
    .ec-stage{background:radial-gradient(ellipse at 43% 49%,#ffa28514,transparent 66%),var(--dsw-alias-bg-base,#fff)}
    .ec-stage.dark{background:radial-gradient(ellipse at 43% 49%,#8f0a283d,transparent 78%),var(--dsw-alias-bg-base,#060408)}
    .ec-stage:not(.dark) #sun stop:nth-child(1){stop-color:#ffbd6a;stop-opacity:.38}
    .ec-stage:not(.dark) #sun stop:nth-child(2){stop-color:#ff956d;stop-opacity:.14}
    .ec-stage:not(.dark) #sun stop:nth-child(3){stop-color:#fd7486}
    .ec-stage:not(.dark) #coral stop:nth-child(2){stop-color:#b3193d}
    .ec-stage:not(.dark) #coral stop:nth-child(3){stop-color:#ce173f}
    .ec-stage:not(.dark) #coral stop:last-child{stop-color:#f24342}
    .ec-stage:not(.dark) #rim stop:first-child{stop-color:#ffefdd}
    .ec-stage:not(.dark) #rim stop:last-child{stop-color:#fff}
    .ec-stage:not(.dark) #ribbons path[fill="url(#rim)"]{opacity:1}
    .ec-stage:not(.dark) #metal stop:first-child{stop-color:#df344a}
    .ec-stage:not(.dark) #metal stop:nth-child(2){stop-color:#b41131}
    .ec-stage:not(.dark) #metal stop:nth-child(3){stop-color:#a10f2d}
    .ec-stage:not(.dark) #metal stop:last-child{stop-color:#850e28}
    .ec-stage:not(.dark) #word g[fill="url(#metal)"]{stroke:#941634}
    .ec-stage:not(.dark) #word g[fill="#721329"]{fill:#f0a880}
    .ec-stage:not(.dark) #sub g{stroke:#832039}
    .ec-stage:not(.dark) #sub path[fill="#ffcc8f"]{fill:#b94b2c}
    .ec-stage:not(.dark) #sub path[stroke="#eeb273"]{stroke:#a5353d}
    .ec-stage:not(.dark) #shadow feDropShadow{flood-color:#a30830;flood-opacity:.18}
    .ec-stage:not(.dark) #gleam{fill:#f8a420}
    .ec-stage:not(.dark) #streaks{opacity:.18}
    .ec-stage:not(.dark) #dial g{stroke:#ed7f49}
    .ec-stage:not(.dark) #dust circle{fill:#e95337}
    .ec-stage:not(.dark) #school ellipse{opacity:0}
  </style><div class="ec-stage"><svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1440 810" preserveAspectRatio="xMidYMid meet" role="img" aria-label="华东师范大学 ECNU ZHIYING">
  <defs>
    <linearGradient id="metal" x1="0" x2="0" y1="0" y2="1">
      <stop stop-color="#fff3d9"/><stop offset=".33" stop-color="white"/><stop offset=".68" stop-color="#fffafa"/><stop offset="1" stop-color="#ffd3b2"/>
    </linearGradient>
    <linearGradient id="coral"><stop stop-color="#e42b5c" stop-opacity="0"/><stop offset=".35" stop-color="#b60a35"/><stop offset=".76" stop-color="#fa264b"/><stop offset="1" stop-color="#ff7546"/></linearGradient>
    <linearGradient id="blade"><stop stop-color="#ffb454" stop-opacity="0"/><stop offset=".65" stop-color="#ff693d"/><stop offset="1" stop-color="#fff1b5"/></linearGradient>
    <linearGradient id="beam"><stop stop-color="#fe0834" stop-opacity="0"/><stop offset=".5" stop-color="#ffc37a"/><stop offset="1" stop-color="#fd0a33" stop-opacity="0"/></linearGradient>
    <radialGradient id="sun"><stop stop-color="#ef143e" stop-opacity=".7"/><stop offset=".52" stop-color="#cb0823" stop-opacity=".32"/><stop offset="1" stop-color="#a7053b" stop-opacity="0"/></radialGradient>
    <radialGradient id="glint"><stop stop-color="#fff9e4"/><stop offset=".24" stop-color="#ffb254" stop-opacity=".88"/><stop offset="1" stop-color="#ff4918" stop-opacity="0"/></radialGradient>
    <linearGradient id="orbit" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#ffe392"/><stop offset=".3" stop-color="#f14250"/><stop offset=".63" stop-color="#bb112e"/><stop offset="1" stop-color="#ffb067"/></linearGradient>
    <linearGradient id="rim" x1=".28" y1="0" x2=".62" y2="1"><stop stop-color="#510d25"/><stop offset="1" stop-color="#b21936"/></linearGradient>
    <clipPath id="school-port"><rect id="school-open" x="-150" y="-29" width="56" height="58"/></clipPath>
    <filter id="focus" x="-15%" width="130%" y="-65%" height="230%"><feGaussianBlur id="blur" stdDeviation="5"/></filter>
    <filter id="soft" x="-30%" width="160%" y="-30%" height="160%"><feGaussianBlur stdDeviation="5"/></filter>
    <filter id="shadow" x="-35%" width="170%" y="-30%" height="170%"><feDropShadow dx="0" dy="7" stdDeviation="11" flood-color="#390015" flood-opacity=".8"/></filter>
    <clipPath id="word-clip"><rect x="-4" y="-2" width="493" height="111" id="reveal"/></clipPath>
    <clipPath id="ribbon-clip"><rect x="-425" y="-160" height="350" id="span" width="0"/></clipPath>
  </defs>
  <g id="ribbons">
    <ellipse cx="-170" cy="0" rx="595" ry="195" fill="url(#sun)" opacity=".55"/>
    <g clip-path="url(#ribbon-clip)">
      <g id="slats" transform="skewX(-26)">
        <path d="M-430-81H339L330-67H-430Z" fill="url(#blade)"/>
        <path d="M-435-60H359V55H-435Z" fill="url(#coral)"/>
        <path d="M-444-59H354V54H-444Z" fill="url(#rim)" opacity=".72"/>
        <path d="M309-60H353V55H301Z" fill="#f2223a"/>
        <path d="M365-60H380V55H365Z" fill="#e61733"/>
        <path d="M388-60H394V55H388Z" fill="#ffb476"/>
        <path d="M-435 62H311V71H-435Z" fill="url(#coral)"/>
        <path d="M-419 76H258V78H-419Z" fill="url(#blade)"/>
      </g>
      <path d="M-560 -92H368M-380 -64H370M-505 60H318" fill="none" stroke="url(#beam)" stroke-width="1.5"/>
      <g id="streaks" transform="translate(0,-115)">${streaks}</g>
    </g>
    <g id="word" filter="url(#focus)" transform="translate(-239 -57) skewX(-10) scale(1.04)">
      <g clip-path="url(#word-clip)">
        <g transform="translate(1 4)" fill="#721329">${letters.map(p=>`<path d="${p}"/>`).join('')}</g>
        <g fill="url(#metal)" stroke="#fff5dc" stroke-width=".7">${letters.map(p=>`<path d="${p}"/>`).join('')}</g>
      </g>
    </g>
    <g id="shimmer"><ellipse rx="46" ry="3" fill="url(#glint)"/><ellipse rx="18" ry="82" fill="url(#glint)" opacity=".8"/><path d="${star}" fill="#fffce0"/></g>
    <g id="sub" fill="none" stroke-linejoin="round" stroke-linecap="square">
      <g stroke="#ffd496" stroke-width="3.6">${letters2.map((path,i)=>`<path class="cap" transform="translate(${i*40-127} 0)" d="${path}"/>`).join('')}</g>
      <path d="M-248 12H-160M160 12H248" opacity=".57" stroke="#eeb273" stroke-width="1.3"/>
      <path d="M-150 12l5 -4 5 4 -5 4Z M140 12l5 -4 5 4 -5 4Z" fill="#ffcc8f"/>
    </g>
  </g>
  <g id="planet">
    <g id="glory">
      <circle r="364" fill="url(#sun)"/>
      <g id="dust">${sparks}</g>
      <g id="dial" fill="none">
        <circle r="225" stroke="#f82f50" stroke-opacity=".27" stroke-width="1.4" stroke-dasharray="281 18 55 14 315 79"/>
        <circle r="195" stroke="url(#orbit)" stroke-width="1.1" stroke-opacity=".8"/>
        <g stroke="#fead70" stroke-width="1.4">${ticks}</g>
      </g>
      <g id="tracer" fill="none" stroke-linecap="round">
        <circle r="206" pathLength="100" stroke="url(#orbit)" stroke-width="8" filter="url(#soft)" opacity=".6"/>
        <circle r="206" pathLength="100" stroke="url(#orbit)" stroke-width="3"/>
        <circle r="213" pathLength="100" stroke="#ffb369" stroke-width=".8"/>
      </g>
      <g id="fire"><circle r="32" fill="url(#glint)"/><path d="${star}" fill="#fff8da"/></g>
    </g>
    <g id="lift">
      <g id="exhaust" transform="translate(-143 154) rotate(-47)">
        <path d="M-195 -1 L23 -22 V22 Z" fill="url(#blade)" opacity=".54"/>
        <path d="M-142 0 L0 -8 V8 Z" fill="url(#blade)"/>
        <path d="M-120 -28 H-45 M-206 15H-91M-153 24H-74" stroke="#ffab61" opacity=".8" stroke-linecap="round" stroke-width="2"/>
      </g>
      <image id="rocket" x="-231" y="-231" width="462" height="462" filter="url(#shadow)" href="${ROCKET_LION}"/>
    </g>
    <g id="scan">
      <ellipse rx="8" ry="190" fill="url(#glint)" opacity=".55"/>
      <path d="M0 -189V189" stroke="#fff4ca" stroke-width="2"/>
      <circle r="4" cy="-189" fill="#ffbc60"/>
      <circle r="4" cy="189" fill="#ffbc60"/>
    </g>
    <g id="gleam" fill="#ffe4a6">
      <path d="${star}" transform="translate(-168 -122) scale(.88)"/>
      <path d="${star}" transform="translate(-192 -96) scale(.36)"/>
      <path d="${star}" transform="translate(124 146) scale(.48)"/>
      <path d="${star}" transform="translate(177 -132) scale(.4)"/>
    </g>
  </g>
  <g id="school">
    <ellipse cx="-122.1" rx="46" ry="46" fill="url(#sun)" opacity=".27"/>
    <image clip-path="url(#school-port)" href="${ECNU_RED}" x="-149" y="-26.9" width="298" height="53.8" preserveAspectRatio="xMidYMid meet"/>
  </g>
  <g id="flash">
    <ellipse rx="405" ry="2.3" fill="url(#beam)"/>
    <ellipse rx="83" ry="9" fill="url(#glint)"/>
  </g>
  </svg></div>`
const svg=root.querySelector('svg')
  const all=selector=>Array.from(svg.querySelectorAll(selector))
  const keyed = Object.fromEntries(all('[id]').map(el=>[el.id,el]))
  const attr=(el,key,value)=>el.setAttribute(key,value)
  const xf=(key,value)=>attr(keyed[key],'transform',value)
  const opacity=(key,value)=>attr(keyed[key],'opacity',unit(value))
  const caps=all('.cap'), bars=all('#slats path')
  const rings=all('#tracer circle')
  const container=root.querySelector('.ec-stage')
  const school=keyed.school.querySelector('image')
  let compact, dark
  return t=>{
    // DSH's theme presenter publishes the resolved scheme on body. Missing = light.
    const resolvedDark=document.body.hasAttribute('data-ds-dark-theme')
    if (resolvedDark!==dark) {
      dark=resolvedDark
      container.classList.toggle('dark',dark)
      attr(school,'href',dark ? ECNU_MARK : ECNU_RED)
    }
    const narrow=window.innerWidth/window.innerHeight<1.14
    if(compact!==narrow){
      compact=narrow
      attr(svg,'viewBox',compact?'0 0 860 1100':'0 0 1440 810')
    }
    const [cx,cy,mx,my,centerX,centerY]=compact?[428,375,406,797,430,550]:[432,413,921,425,720,405]
    const s = smooth(t,570,1130), pop=out(t,970,1620)
    const breath=Math.sin(t*.004)
    xf('planet',`translate(${cx} ${cy})`)
    xf('glory',`scale(${.56+.44*out(t,1000,1580)})`)
    opacity('glory',smooth(t,1010,1220))
    xf('dial',`rotate(${-72+65*pop+t*.004})`)
    xf('dust',`rotate(${t*.012}) scale(${.85+.18*pop+.02*breath})`)
    const sweep=out(t,1150,1790)
    const trail=97*sweep-20*smooth(t,1790,2200)
    rings.forEach((el,i)=>attr(el,'stroke-dasharray',i===2?`${trail*.58} 120`:`${trail} 120`))
    const rot = -142 + t*.012
    xf('tracer',`rotate(${rot})`)
    const angle=(rot+trail*3.6)*Math.PI/180
    xf('fire',`translate(${206*Math.cos(angle)} ${206*Math.sin(angle)}) scale(${1-.35*smooth(t,1370,1850)})`)
    opacity('fire',smooth(t,1150,1230))
    const enter=out(t,540,1220)
    const brake=12*Math.sin(Math.PI*smooth(t,860,1340))
    const px=-446*(1-enter)+brake+3*Math.sin(.006*t)
    const py=418*(1-enter)-brake+5*breath
    xf('lift', 'translate('+px+' '+py+') rotate('+(-10*(1-enter)+2*breath)+')')
    opacity('lift', smooth(t,560,910))
    opacity('exhaust', (1-smooth(t,960,1440))*.87)
    xf('scan', 'translate('+(-184+368*smooth(t,925,1305))+' 0)')
    opacity('scan',smooth(t,925,1010)*(1-smooth(t,1170,1305)))
    opacity('gleam',smooth(t,1220,1650)*(.8+.18*Math.sin(t*.013)))
    xf('ribbons',`translate(${mx} ${my}) scale(${compact?.92:1})`)
    opacity('ribbons',smooth(t,1330,1550))
    bars.forEach((el,i)=>{
      const start=i===0?1340:i<6?1415:1490
      const sweep=out(t,start,start+360)
      attr(el,'transform','translate(-442 0) scale('+sweep+' 1) translate(442 0)')
    })
    attr(keyed.span,'width',873*out(t,1340,1690))
    xf('streaks',`translate(${100*out(t,1430,1820)-100} -117)`)
    const show=out(t,1640,2130)
    const focus=smooth(t,1650,2040)
    attr(keyed.blur,'stdDeviation',6*(1-focus))
    attr(keyed.word,'filter',focus===1?'none':'url(#focus)')
    attr(keyed.reveal,'width',500*show)
    xf('word',`translate(${-239-48*(1-show)} -57) skewX(-10) scale(1.04)`)
    opacity('word',smooth(t,1645,1850))
    xf('shimmer',`translate(${-232+490*show} ${-50+Math.sin(show*Math.PI)*74})`)
    opacity('shimmer',smooth(t,1635,1700)*(1-smooth(t,1900,2070)))
    xf('sub',`translate(-7 ${105+16*(1-out(t,1970,2320))})`)
    opacity('sub',smooth(t,1970,2210))
    caps.forEach((el,i)=>attr(el,'opacity',smooth(t,1980+i*43,2110+i*43)))
    // The seal occupies the square left section of the original campus wordmark.
    // Introduce the seal alone, then expose the rest of the same unmodified SVG.
    const x=centerX+(mx-centerX)*s,y=centerY+(my-142-centerY)*s
    const size=(3.25-2.29*s)*(.81+.19*out(t,0,340))
    attr(keyed['school-open'],'width',56+245*smooth(t,810,1180))
    xf('school','translate('+x+' '+y+') scale('+size+') translate('+(122.1*(1-s))+' 0)')
    opacity('school',smooth(t,0,215))
    xf('flash','translate('+centerX+' '+(centerY+107)+') scale('+(.09+.67*out(t,0,462))+')')
    opacity('flash',smooth(t,12,164)*(1-smooth(t,197,503)))
  }
}
