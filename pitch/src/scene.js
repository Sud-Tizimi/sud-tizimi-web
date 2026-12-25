/* 556 sheets of paper, one for every case a civil judge gets in a month.
   The same sheets build every picture of the talk. World units are stage pixels:
   the origin is the middle of the 1920 x 1080 stage and y points up. */
window.createScene = function (canvas, calm) {
  const N = 556, TAU = Math.PI * 2, CAM = 1700;
  const gl = canvas.getContext('webgl2', { antialias: true, alpha: false, powerPreference: 'high-performance' });
  if (!gl) return null;

  /* --- Shaders ----------------------------------------------------------- */
  const SKY = `
  uniform float uDawn, uDay, uTime; uniform vec2 uRes;
  float hash(vec2 p){ return fract(sin(dot(p, vec2(127.1,311.7))) * 43758.5453); }
  float noise(vec2 p){ vec2 i=floor(p), f=fract(p); f=f*f*(3.-2.*f);
    return mix(mix(hash(i),hash(i+vec2(1,0)),f.x), mix(hash(i+vec2(0,1)),hash(i+vec2(1,1)),f.x), f.y); }
  vec3 sky(vec2 uv){
    float drift = noise(uv*vec2(1.6,2.4) + vec2(uTime*.018, -uTime*.011));
    float h = clamp(uv.y*.8 + (1.-uv.x)*.34 + (drift-.5)*.16, 0., 1.);
    vec3 top  = mix(vec3(.024,.055,.150), vec3(.045,.115,.300), uDawn);
    vec3 mid  = mix(vec3(.040,.095,.245), vec3(.085,.235,.450), uDawn);
    vec3 low  = mix(vec3(.060,.150,.330), vec3(.290,.470,.600), uDawn);
    vec3 c = mix(low, mid, smoothstep(0., .42, h)); c = mix(c, top, smoothstep(.36, 1., h));
    float a = uRes.x/uRes.y;
    float d = distance(vec2(uv.x*a, uv.y), vec2(1.03*a, -.32 + uDawn*.13));
    float sun = smoothstep(1.02 + uDawn*uDawn*.62, .10, d);
    c = mix(c, vec3(.905,.640,.395), sun*sun*(.10 + uDawn*.80));
    c = mix(c, vec3(.965,.978,.985), uDay);
    return c + (hash(gl_FragCoord.xy + fract(uTime)) - .5) / 255.;
  }`;
  const program = (vs, fs) => {
    const p = gl.createProgram();
    for (const [type, src] of [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, fs]]) {
      const s = gl.createShader(type);
      gl.shaderSource(s, '#version 300 es\nprecision highp float;\n' + src); gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
      gl.attachShader(p, s);
    }
    gl.linkProgram(p);
    const u = {};
    for (let i = 0, n = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS); i < n; i++) {
      const name = gl.getActiveUniform(p, i).name; u[name] = gl.getUniformLocation(p, name);
    }
    return { p, u };
  };
  const back = program(
    `void main(){ vec2 v = vec2((gl_VertexID<<1)&2, gl_VertexID&2); gl_Position = vec4(v*2.-1., .9999, 1.); }`,
    SKY + `out vec4 o; void main(){ o = vec4(sky(gl_FragCoord.xy/uRes), 1.); }`);
  const paper = program(`
    layout(location=0) in vec2 aQ; layout(location=1) in vec4 aPos; layout(location=2) in vec4 aRot; layout(location=3) in vec4 aCol;
    uniform vec2 uView; uniform float uTime; out vec2 vUv; out vec3 vP; out vec4 vCol; flat out float vSeed;
    mat3 rot(vec3 r){ vec3 c=cos(r), s=sin(r);
      return mat3(c.z,s.z,0., -s.z,c.z,0., 0.,0.,1.) * mat3(c.y,0.,-s.y, 0.,1.,0., s.y,0.,c.y) * mat3(1.,0.,0., 0.,c.x,s.x, 0.,-s.x,c.x); }
    void main(){
      vSeed = float(gl_InstanceID); vUv = aQ + .5; vCol = aCol;
      float y = aQ.y*2.;
      vec3 q = vec3(aQ.x*100., aQ.y*141., 0.);
      q.z += aRot.w*(y*y - .33)*46. + aRot.w*sin(uTime*1.7 + vSeed + y*2.)*7.;
      vec3 p = rot(aRot.xyz)*(q*aPos.w) + aPos.xyz; vP = p;
      float d = ${CAM}. - p.z;
      gl_Position = vec4(p.xy*2./uView*${CAM}., d*1.00803 - 40.16, d);
    }`,
    SKY + `
    in vec2 vUv; in vec3 vP; in vec4 vCol; flat in float vSeed; out vec4 o;
    void main(){
      vec3 n = normalize(cross(dFdx(vP), dFdy(vP)));
      vec3 light = normalize(vec3(.45,.55,.75));
      float lit = .54 + .52*abs(dot(n, light));
      float rows = 17., r = floor(vUv.y*rows), f = fract(vUv.y*rows), fine = fwidth(vUv.y*rows);
      float len = .5 + .36*hash(vec2(r, vSeed)); if (r > 14.) len = .42;
      float ink = smoothstep(.30,.36,f)*smoothstep(.70,.64,f)*step(.12,vUv.x)*step(vUv.x,len)*step(1.5,r)*step(r,15.);
      if (r == 13.) ink = 0.;
      vec3 c = vCol.rgb*lit*vCol.a;
      c *= 1. - ink*.36*(1.-smoothstep(.35,.9,fine));
      float fog = clamp((-vP.z - 250.)/2300., 0., 1.); fog = 1. - (1.-fog)*(1.-fog);
      o = vec4(mix(c, sky(gl_FragCoord.xy/uRes), max(fog, uDay)), 1.);
    }`);

  /* --- Buffers ----------------------------------------------------------- */
  const SEG = 8, quad = [];
  for (let i = 0; i <= SEG; i++) for (const x of [-.5, .5]) quad.push(x, i / SEG - .5);
  const vao = gl.createVertexArray(); gl.bindVertexArray(vao);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(quad), gl.STATIC_DRAW);
  gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
  const data = new Float32Array(N * 12), buf = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, buf); gl.bufferData(gl.ARRAY_BUFFER, data.byteLength, gl.DYNAMIC_DRAW);
  for (let a = 0; a < 3; a++) {
    gl.enableVertexAttribArray(a + 1); gl.vertexAttribPointer(a + 1, 4, gl.FLOAT, false, 48, a * 16); gl.vertexAttribDivisor(a + 1, 1);
  }
  const emptyVao = gl.createVertexArray();

  /* --- Pictures ---------------------------------------------------------- */
  const R = new Float32Array(N * 6); let seed = 20261225;
  const rand = () => { seed = (seed * 1664525 + 1013904223) >>> 0; return seed / 4294967296; };
  for (let i = 0; i < R.length; i++) R[i] = rand();
  const r = (i, k) => R[i * 6 + k], mix = (a, b, t) => a + (b - a) * t;
  const PAPER = [.93, .955, .98], TURQ = [.36, .84, .90], GOLD = [.96, .74, .30], FAR = [.50, .63, .84];

  // The mark of Faysal AI: an open double ring, one gold point at the bottom.
  const ring = (cx, cy, k, spin) => (i, t, o) => {
    if (i === N - 1) { o.x = cx; o.y = cy - 392 * k; o.z = 60; o.s = .34 * k; o.c = GOLD; o.l = 1.25; o.b = 0; return; }
    const inner = i % 4 === 0, half = inner ? i & 4 : i & 1, gap = .15;
    const u = (r(i, 0) + t * spin * (inner ? -1 : 1) * .5 + 10) % 1;
    const a = Math.PI / 2 + (half ? 1 : -1) * (gap + u * (Math.PI - 2 * gap));
    const edge = Math.min(u, 1 - u) * 14, rad = (inner ? 316 : 392 + (r(i, 1) - .5) * 54) * k;
    o.x = cx + Math.cos(a) * rad; o.y = cy + Math.sin(a) * rad; o.z = (r(i, 2) - .5) * 70 * k + Math.sin(t * .7 + a * 3) * 16;
    o.rz = a - Math.PI / 2 + (r(i, 3) - .5) * .9; o.rx = (r(i, 4) - .5) * 1.1 + Math.sin(t * .6 + i) * .16; o.ry = (r(i, 5) - .5) * 1.1;
    o.s = (inner ? .15 : .40) * k * Math.min(1, edge); o.c = inner ? TURQ : PAPER; o.l = inner ? 1.05 : .98; o.b = .5;
  };

  // The courthouse: pediment, entablature, six columns, steps.
  const COURT = []; {
    const w = 590, put = (x, y, z) => COURT.push([x, y, z]);
    for (const z of [30, -40]) {
      for (let j = 0; j < 6; j++) { const n = 19 - j * 3, span = w * (1 - j / 6.2); for (let k = 0; k < n; k++) put(n > 1 ? (k / (n - 1) - .5) * span : 0, 214 + j * 27, z); }
      for (let k = 0; k < 21; k++) put((k / 20 - .5) * w, 178, z);
      for (let c = 0; c < 6; c++) for (let j = 0; j < 12; j++) for (const d of [-13, 13]) put((c / 5 - .5) * (w - 70) + d, 140 - j * 26, z);
    }
    for (let row = 0; COURT.length < N; row++) { const n = Math.min(23, N - COURT.length), span = w - 6 + row * 30; for (let k = 0; k < n; k++) put((k / (n - 1) - .5) * span, -176 - row * 27, 40 - row * 6); }
  }
  const road = (u) => [mix(-1010, 1010, u), -300 + 395 * Math.pow(u, 1.35)];

  const forms = {
    title: ring(440, 0, 1, .012),
    storm(i, t, o) {
      const fall = (r(i, 1) + t * (.035 + .03 * r(i, 3))) % 1;
      o.x = mix(-1250, 1450, r(i, 0)) + Math.sin(t * .6 + i) * 60; o.y = mix(980, -980, fall); o.z = mix(-1500, 520, r(i, 2));
      if (o.x < 180 && o.z > -300) o.z -= 900;
      o.rx = Math.sin(t * (.5 + r(i, 4)) + i) * 1.3; o.ry = Math.cos(t * (.4 + r(i, 5)) + i * 2) * 1.2; o.rz = (r(i, 3) - .5) * 2 + Math.sin(t * .3 + i) * .4;
      o.s = .95; o.l = o.x < 180 ? .36 : .95; o.b = 1;
    },
    // 22 working days, one row each: 25 or 26 cases a day.
    month(i, t, o) {
      const row = i % 22, col = (i / 22) | 0, now = ((t * 1.6) | 0) % 25;
      o.x = 105 + col * 32; o.y = 352 - row * 33.5; o.z = 0; o.s = .2; o.l = .74;
      const today = row === 7 && col === now; if (today) { o.c = GOLD; o.s = .42; o.z = 120; o.l = 1.15; }
    },
    // Four documents of one case step forward, the rest wait in the dark.
    chain(i, t, o) {
      if (i < 4) { o.x = -792; o.y = 178 - i * 168; o.z = 0; o.s = .84; o.rz = (r(i, 0) - .5) * .12; o.ry = .22 + Math.sin(t * .8 + i) * .05; o.b = .3; o.l = 1.02; return; }
      const a = r(i, 0) * TAU + t * .02; o.x = Math.cos(a) * mix(600, 2600, r(i, 1)); o.y = Math.sin(a) * mix(500, 1500, r(i, 2)); o.z = mix(-1500, -2300, r(i, 3));
      o.rx = r(i, 4) * 2 + t * .1; o.ry = r(i, 5) * 2; o.s = 1.1; o.l = .5; o.b = .5;
    },
    // Paper flows into the product.
    feed(i, t, o) {
      const u = (r(i, 0) + t * .055) % 1, e = u * u * (3 - 2 * u), open = Math.pow(1 - e, 1.3);
      o.x = mix(-1500, -330, u); o.y = -245 + (r(i, 1) - .5) * 400 * open + (r(i, 3) - .5) * 230 * (1 - open); o.z = mix((r(i, 2) - .5) * 1300 - 200, -60, e);
      o.rx = (r(i, 4) - .5) * 3 * open + t * .2 * open; o.ry = mix(r(i, 5) * 2, 1.1, e); o.rz = (r(i, 3) - .5) * 1.6 * open;
      o.s = .62 * Math.min(1, u * 10) * Math.min(1, (1 - u) * 5); o.l = .9; o.b = .8;
    },
    away(i, t, o) { forms.chain(i + 4 < N ? i + 4 : i, t, o); o.z -= 200; },
    // Two piles in the true proportion of cases: 235 sheets for 2024, 321 for 2025.
    piles(i, t, o) {
      const late = i >= 235, j = late ? i - 235 : i;
      o.x = (late ? 700 : 340) + (r(i, 0) - .5) * 16; o.y = -310 + j * 1.86; o.z = (r(i, 1) - .5) * 16; o.rx = -1.33; o.rz = (r(i, 2) - .5) * .16;
      o.s = 2.25; o.l = late && j > 234 ? 1.12 : .9; o.c = late && j > 234 ? GOLD : PAPER;
    },
    // Areas in the true proportion of money: all, Uzbekistan, the third year.
    market(i, t, o) {
      const a = i * 2.399963, rad = 17.2 * Math.sqrt(i + .5);
      o.x = 460 + Math.cos(a) * rad; o.y = -20 + Math.sin(a) * rad; o.z = Math.sin(rad * .022 - t * 1.4) * 16;
      o.s = i < 31 ? .2 : .175; o.c = i < 31 ? GOLD : i < 207 ? TURQ : FAR; o.l = i < 31 ? 1.1 : i < 207 ? .9 : .8; o.rz = a * .02;
    },
    court(i, t, o) {
      const c = COURT[i]; o.x = -572 + c[0]; o.y = -92 + c[1]; o.z = c[2]; o.s = .25; o.l = .93; o.rz = (r(i, 0) - .5) * .12; o.ry = .28 + Math.sin(t * .5) * .1;
      const a = o.ry - .28; o.x += c[2] * a * 2;
    },
    road(i, t, o) {
      const lane = i % 4, u = (((i / 4) | 0) + .5) / 139, p = road(u);
      o.x = p[0]; o.y = p[1] - 28 + Math.sin(u * 9 - t * 1.2) * 5; o.z = 160 - lane * 92; o.rx = -1.18; o.rz = -.12; o.s = .56; o.c = u < .13 ? TURQ : u > .79 ? GOLD : PAPER; o.l = u < .13 || u > .79 ? 1 : .82;
    },
    // Five frames, 111 sheets each; the one left over waits behind the first.
    team(i, t, o) {
      const who = i % 5, k = (i / 5) | 0, inner = k % 3 === 0, n = inner ? 38 : 74, at = inner ? k / 3 : k - 1 - ((k / 3) | 0);
      const a = (at / n) * TAU + t * (inner ? -.07 : .05) * (who & 1 ? -1 : 1), rad = inner ? 112 : 137 + Math.sin(at * 2.4) * 5;
      o.x = -720 + who * 360 + Math.cos(a) * rad; o.y = 92 + Math.sin(a) * rad; o.z = Math.sin(a * 3 + t) * 10;
      o.rz = a - Math.PI / 2 + (r(i, 3) - .5) * .5; o.rx = (r(i, 4) - .5) * .8; o.ry = (r(i, 5) - .5) * .8; o.s = inner ? .07 : .17; o.c = inner ? TURQ : PAPER; o.b = .4;
    },
    final: ring(440, 0, 1, .02),
    gone(i, t, o) { o.x = mix(-1300, 1300, r(i, 0)); o.y = -1500; o.z = -400; o.s = .5; },
  };

  /* --- Motion: every sheet is a critically damped spring ------------------ */
  const cur = new Float32Array(N * 13), vel = new Float32Array(N * 3); let first = true;
  const o = {}; let form = forms.gone, since = 0, time = 0, last = 0, visible = true;
  const look = { dawn: 0, day: 0 }, goal = { dawn: 0, day: 0 };
  let W = 1, H = 1, view = [1920, 1080];

  function step(dt) {
    time += dt; since += dt;
    const k0 = calm ? 1 : 1 - Math.exp(-dt * 1.6);
    look.dawn += (goal.dawn - look.dawn) * k0; look.day += (goal.day - look.day) * (calm ? 1 : 1 - Math.exp(-dt * 5));
    const t = calm ? 12 : time;
    for (let i = 0; i < N; i++) {
      o.x = o.y = o.z = o.rx = o.ry = o.rz = o.b = 0; o.s = 1; o.l = 1; o.c = PAPER;
      form(i, t, o);
      const c = i * 13, v = i * 3, want = [o.x, o.y, o.z];
      if (first || calm) {
        cur.set([o.x, o.y, o.z, o.s, o.rx, o.ry, o.rz, o.b, o.c[0], o.c[1], o.c[2], o.l], c);
      } else if (since > r(i, 4) * .45) {
        const k = 3.4 + r(i, 5) * 3.2;
        for (let a = 0; a < 3; a++) {
          // Exact step of the spring, so a slow computer shows the same path.
          const x0 = cur[c + a] - want[a], e = Math.exp(-k * dt), j = (vel[v + a] + k * x0) * dt;
          vel[v + a] = (vel[v + a] - k * j) * e; cur[c + a] = want[a] + (x0 + j) * e;
        }
        const e = 1 - Math.exp(-k * .95 * dt), rest = [o.s, o.rx, o.ry, o.rz, o.b, o.c[0], o.c[1], o.c[2], o.l];
        for (let a = 0; a < 9; a++) cur[c + 3 + a] += (rest[a] - cur[c + 3 + a]) * e;
      }
      const d = i * 12;
      for (let a = 0; a < 12; a++) data[d + a] = cur[c + a];
    }
    first = false;
  }
  function draw() {
    gl.viewport(0, 0, W, H); gl.clear(gl.DEPTH_BUFFER_BIT);
    for (const [prog, sheets] of [[back, false], [paper, true]]) {
      gl.useProgram(prog.p);
      gl.uniform1f(prog.u.uDawn, look.dawn); gl.uniform1f(prog.u.uDay, look.day); gl.uniform1f(prog.u.uTime, calm ? 0 : time % 3600); gl.uniform2f(prog.u.uRes, W, H);
      if (!sheets) { gl.disable(gl.DEPTH_TEST); gl.bindVertexArray(emptyVao); gl.drawArrays(gl.TRIANGLES, 0, 3); continue; }
      gl.enable(gl.DEPTH_TEST); gl.uniform2f(prog.u.uView, view[0], view[1]);
      gl.bindVertexArray(vao); gl.bindBuffer(gl.ARRAY_BUFFER, buf); gl.bufferSubData(gl.ARRAY_BUFFER, 0, data);
      gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, quad.length / 2, N);
    }
  }
  function frame(now) {
    if (!visible) return;
    const dt = Math.min((now - last) / 1000 || .016, .1); last = now;
    step(dt); draw();
    // A calm scene stands still, so it is drawn only when something changes.
    if (!calm) requestAnimationFrame(frame);
  }
  return {
    N, road,
    go(name, dawn, day) {
      form = forms[name] || forms.gone; since = 0; goal.dawn = dawn; goal.day = day ? 1 : 0;
      if (calm) requestAnimationFrame(frame);
    },
    start(name) { form = forms[name]; step(0); first = true; form = forms.storm; time = 3; step(0); form = forms[name]; since = 0; last = performance.now(); requestAnimationFrame(frame); },
    resize(w, h, scale) {
      const ratio = Math.min(devicePixelRatio || 1, 2);
      W = canvas.width = Math.round(w * ratio); H = canvas.height = Math.round(h * ratio); view = [w / scale, h / scale];
      if (calm) requestAnimationFrame(frame);
    },
  };
};
