// S4 globe for the V0.8 opener: a dotted Earth, the compute engine (origin) and CDN edge nodes.
// render(t) receives the film time in seconds (same numbers as scenes/v08-opener.py) and is a pure function of t.
//   upload[0]..upload[1]  pulses run from the user to the origin (the globe is out of focus behind the upload card)
//   spread               the origin pushes the dataset out to the CDN edges, which light up as it arrives
//   open                 the same dataset opened twice: from the origin (long arc, slow) and from the nearest edge (short, fast)
// Times are film seconds, passed in by scenes/v08-opener.py. Node positions are illustrative, not the real network.

export default async function setup({ THREE, renderer, width, height, params }) {
  const UPLOAD = params.upload ?? [7.8, 9.2], SPREAD = params.spread ?? 9.55, OPEN = params.open ?? 10.15
  const SLOW = params.slow ?? 1.0, FAST = params.fast ?? 0.1
  const clamp = (x) => Math.min(1, Math.max(0, x))
  const ease = (x) => 1 - Math.pow(1 - clamp(x), 3)
  const rad = THREE.MathUtils.degToRad
  const at = (lat, lon, r = 1) => {
    const p = rad(90 - lat), q = rad(lon + 180)
    return new THREE.Vector3(-r * Math.sin(p) * Math.cos(q), r * Math.cos(p), r * Math.sin(p) * Math.sin(q))
  }
  const px = height / 1290 // sizes below are in pixels of a 1290 px tall layer (1080p output)

  // ---- land mask from Natural Earth 1:110m (TopoJSON), drawn once into an equirectangular canvas
  const topo = await (await fetch('./vendor/land-110m.json')).json()
  const { scale: [sx, sy], translate: [tx, ty] } = topo.transform
  const arcs = topo.arcs.map((a) => { let x = 0, y = 0; return a.map(([dx, dy]) => [(x += dx) * sx + tx, (y += dy) * sy + ty]) })
  const outline = (ids) => ids.flatMap((i, k) => { const a = i < 0 ? arcs[~i].slice().reverse() : arcs[i]; return k ? a.slice(1) : a })
  const MW = 2048, MH = 1024, g = new OffscreenCanvas(MW, MH).getContext('2d')
  g.fillStyle = '#fff'
  for (const geo of topo.objects.land.geometries) for (const poly of geo.type === 'Polygon' ? [geo.arcs] : geo.arcs) {
    g.beginPath()
    for (const r of poly) outline(r).forEach(([lon, lat], k) => g[k ? 'lineTo' : 'moveTo']((lon + 180) / 360 * MW, (90 - lat) / 180 * MH))
    g.fill('evenodd')
  }
  const mask = g.getImageData(0, 0, MW, MH).data
  const land = (lat, lon) => mask[(Math.min(MH - 1, ((90 - lat) / 180 * MH) | 0) * MW + Math.min(MW - 1, ((lon + 180) / 360 * MW) | 0)) * 4] > 127

  const scene = new THREE.Scene()
  const globe = new THREE.Group()
  scene.add(globe)
  const camera = new THREE.PerspectiveCamera(30, width / height, 0.1, 100)
  camera.position.set(0, 0, 6.2)

  // ---- body (hides the far side) and atmosphere rim
  const body = new THREE.Mesh(new THREE.SphereGeometry(0.995, 96, 64), new THREE.MeshBasicMaterial({ color: 0x070b16, transparent: true, opacity: 0.9 }))
  body.renderOrder = -1 // first: it writes depth, so the far side's dots and arcs are hidden and the near side draws on top
  globe.add(body)
  const additive = { transparent: true, depthWrite: false, blending: THREE.CustomBlending, blendSrc: THREE.SrcAlphaFactor, blendDst: THREE.OneFactor, blendSrcAlpha: THREE.OneFactor, blendDstAlpha: THREE.OneFactor }
  scene.add(new THREE.Mesh(new THREE.SphereGeometry(1.14, 96, 64), new THREE.ShaderMaterial({
    ...additive, side: THREE.BackSide,
    vertexShader: 'varying vec3 vN; varying vec3 vV; void main(){ vec4 mv = modelViewMatrix * vec4(position, 1.); vN = normalize(normalMatrix * normal); vV = normalize(-mv.xyz); gl_Position = projectionMatrix * mv; }',
    // back faces: dot(n, v) runs from about -0.48 at the globe's edge to 0 at the outer edge -> glow hugs the globe, fades out
    fragmentShader: 'varying vec3 vN; varying vec3 vV; void main(){ float f = pow(clamp(-dot(vN, vV) / 0.48, 0., 1.), 3.); gl_FragColor = vec4(vec3(0.25, 0.48, 1.0), f * 0.38); }',
  })))

  // ---- land as dots (Fibonacci lattice, kept where the mask says land); dim toward the limb
  const pts = []
  for (let i = 0, N = 30000; i < N; i++) {
    const y = 1 - (2 * (i + 0.5)) / N, lat = THREE.MathUtils.radToDeg(Math.asin(y))
    const lon = ((i * 137.50776405) % 360) - 180
    if (land(lat, lon)) pts.push(...at(lat, lon, 1.002).toArray())
  }
  const dotGeo = new THREE.BufferGeometry()
  dotGeo.setAttribute('position', new THREE.Float32BufferAttribute(pts, 3))
  globe.add(new THREE.Points(dotGeo, new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, uniforms: { uSize: { value: 3.1 * px } },
    vertexShader: 'uniform float uSize; varying float vF; void main(){ vec4 mv = modelViewMatrix * vec4(position, 1.); vF = dot(normalize(normalMatrix * position), normalize(-mv.xyz)); gl_PointSize = uSize; gl_Position = projectionMatrix * mv; }',
    fragmentShader: 'varying float vF; void main(){ float d = length(gl_PointCoord - .5); if (d > .5) discard; float a = smoothstep(.5, .25, d) * smoothstep(0., .45, vF); gl_FragColor = vec4(0.55, 0.68, 1.0, a * 0.95); }',
  })))

  // ---- nodes
  const glowTex = (() => {
    const c = new OffscreenCanvas(128, 128), x = c.getContext('2d'), gr = x.createRadialGradient(64, 64, 0, 64, 64, 64)
    gr.addColorStop(0, 'rgba(255,255,255,1)'); gr.addColorStop(0.18, 'rgba(255,255,255,.9)'); gr.addColorStop(0.4, 'rgba(255,255,255,.25)'); gr.addColorStop(1, 'rgba(255,255,255,0)')
    x.fillStyle = gr; x.fillRect(0, 0, 128, 128)
    return new THREE.CanvasTexture(c)
  })()
  const node = (lat, lon, color, size) => {
    const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: glowTex, color, ...additive }))
    s.position.copy(at(lat, lon, 1.01))
    s.userData.size = size
    globe.add(s)
    return s
  }
  const ring = (n, color) => {
    const m = new THREE.Mesh(new THREE.RingGeometry(0.9, 1, 48), new THREE.MeshBasicMaterial({ color, ...additive, side: THREE.DoubleSide }))
    m.position.copy(n.position).multiplyScalar(1.001)
    m.lookAt(n.position.clone().multiplyScalar(2))
    globe.add(m)
    return m
  }
  const C = { origin: new THREE.Color('#b69cff'), edge: new THREE.Color('#5fe3ff'), user: new THREE.Color('#ffffff') }
  const USER = [30.3, 120.2], ORIGIN = [47, 62], NEAR = [36.5, 112.5] // NEAR: the user's closest edge (placed apart enough to read)
  const EDGES = [NEAR, [39.9, 116.4], [22.5, 114.1], [30.7, 104.1], [1.35, 103.8], [35.7, 139.7], [37.6, 127.0], [19.1, 72.9], [-33.9, 151.2], [13.8, 100.5], [-6.2, 106.8], [43.1, 131.9]]
  const user = node(...USER, C.user, 0.085), origin = node(...ORIGIN, C.origin, 0.12)
  const edges = EDGES.map((e) => node(...e, C.edge, 0.06))
  const originRing = ring(origin, C.origin), userRing = ring(user, C.user)
  const edgeRings = edges.map((e) => ring(e, C.edge)) // only the first (nearest) one is used

  // ---- arcs: great-circle paths lifted off the surface, drawn by a tube with a moving bright head
  const arcMat = (color) => new THREE.ShaderMaterial({
    ...additive, uniforms: { uColor: { value: color }, uDraw: { value: 0 }, uHead: { value: -1 }, uTail: { value: 0.2 }, uBase: { value: 0.2 }, uOpacity: { value: 1 } },
    vertexShader: 'varying float vS; void main(){ vS = uv.x; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }',
    fragmentShader: `uniform vec3 uColor; uniform float uDraw, uHead, uTail, uBase, uOpacity; varying float vS;
      void main(){ float head = smoothstep(uHead - uTail, uHead, vS) * step(vS, uHead); float a = (uBase * step(vS, uDraw) + head) * uOpacity;
        if (a < 0.003) discard; gl_FragColor = vec4(mix(uColor, vec3(1.), head * .55), min(a, 1.));
        #include <colorspace_fragment>
      }`,
  })
  const arc = (a, b, color, lift = 1) => {
    const A = at(...a), B = at(...b), ang = A.angleTo(B), pts = []
    for (let i = 0; i <= 48; i++) {
      const s = i / 48, p = new THREE.Vector3().copy(A).applyAxisAngle(new THREE.Vector3().crossVectors(A, B).normalize(), ang * s)
      pts.push(p.multiplyScalar(1.004 + lift * (0.04 + 0.32 * ang / Math.PI) * Math.sin(Math.PI * s)))
    }
    const m = new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), 160, 0.0042, 8), arcMat(color))
    globe.add(m)
    return m.material.uniforms
  }
  const upArc = arc(USER, ORIGIN, C.origin, 1.15)
  const spread = EDGES.map((e) => arc(ORIGIN, e, C.edge))
  const slowArc = arc(ORIGIN, USER, C.origin, 1.15)
  const fastArc = arc(NEAR, USER, C.edge, 2.5)

  const LON0 = 104, LAT0 = 24
  const TRAVEL = 0.38, STAGGER = 0.032 // seconds: how long a spread arc takes, and how far apart they leave the origin
  return (t) => {
    globe.rotation.set(rad(LAT0), rad(-90 - LON0) - 0.045 * (t - SPREAD), 0)

    // upload: a stream of pulses from the user to the origin
    const up = clamp((t - UPLOAD[0]) / 0.3) * (1 - clamp((t - UPLOAD[1]) / 0.3))
    upArc.uDraw.value = 1
    upArc.uBase.value = 0.16
    upArc.uOpacity.value = up
    upArc.uHead.value = t > UPLOAD[0] ? (((t - UPLOAD[0]) / 0.45) % 1) * 1.3 : -1
    upArc.uTail.value = 0.25

    // the origin pushes the dataset to every edge; each edge lights up when it arrives
    spread.forEach((u, k) => {
      const p = ease((t - SPREAD - STAGGER * k) / TRAVEL)
      u.uDraw.value = p
      u.uHead.value = p > 0 && p < 1 ? p : -1
      u.uTail.value = 0.18
      u.uBase.value = 0.22 - 0.1 * clamp((t - OPEN) / 0.4)
      const hit = t - (SPREAD + STAGGER * k + TRAVEL)
      edges[k].material.opacity = 0.35 + 0.65 * clamp(hit / 0.15)
      edges[k].scale.setScalar(edges[k].userData.size * (1 + 0.6 * Math.exp(-Math.max(0, hit) * 6) * (hit > 0)))
      // only the nearest edge sends out a ring: it is the one the reopen below is served from
      edgeRings[k].scale.setScalar(k === 0 && hit > 0 ? 0.02 + 0.1 * ease(hit / 0.7) : 0.0001)
      edgeRings[k].material.opacity = k === 0 && hit > 0 ? 0.9 * (1 - clamp(hit / 0.7)) : 0
    })

    // open the same dataset twice: from the origin (slow) and from the nearest edge (10x faster)
    slowArc.uDraw.value = t > OPEN ? 1 : 0
    slowArc.uBase.value = 0.1
    slowArc.uHead.value = t > OPEN ? Math.min(1.25, (t - OPEN) / SLOW * 1.25) : -1
    slowArc.uTail.value = 0.3
    fastArc.uDraw.value = t > OPEN ? 1 : 0
    fastArc.uBase.value = 0.25
    fastArc.uHead.value = t > OPEN ? Math.min(1.6, (t - OPEN) / FAST * 1.6) : -1
    fastArc.uTail.value = 0.6

    const flash = (t0) => (t > t0 ? Math.exp(-(t - t0) * 5) : 0)
    origin.scale.setScalar(origin.userData.size * (1 + 0.35 * Math.sin(t * 3.1) ** 2))
    user.scale.setScalar(user.userData.size * (1 + 0.9 * flash(OPEN + FAST) + 0.6 * flash(OPEN + SLOW)))
    originRing.scale.setScalar(0.03 + 0.12 * ((t * 0.7) % 1))
    originRing.material.opacity = 0.7 * (1 - ((t * 0.7) % 1))
    const u = clamp((t - OPEN - FAST) / 0.7)
    userRing.scale.setScalar(t > OPEN + FAST ? 0.02 + 0.1 * ease(u) : 0.0001)
    userRing.material.opacity = t > OPEN + FAST ? 0.9 * (1 - u) : 0

    renderer.render(scene, camera)
  }
}
