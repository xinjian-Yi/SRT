import * as T from './media/vendor/three/three.module.min.js';

const box = new T.BoxGeometry(1, 1, 1, 6, 6, 6);
const point = new T.Vector3(),
  inner = new T.Vector3();
for (let i = 0; i < box.attributes.position.count; i++) {
  point.fromBufferAttribute(box.attributes.position, i);
  inner.copy(point).clampScalar(-0.37, 0.37);
  point.sub(inner).normalize();
  box.attributes.normal.setXYZ(i, point.x, point.y, point.z);
  inner.addScaledVector(point, 0.13);
  box.attributes.position.setXYZ(i, inner.x, inner.y, inner.z);
}
const sphere = new T.SphereGeometry(1, 18, 14);
const tube = new T.CylinderGeometry(1, 1, 1, 16);
const up = new T.Vector3(0, 1, 0),
  direction = new T.Vector3();
const colors = { synthesis: 0x238abd, execution: 0x30976d, control: 0x9068b9 };
function coat(color, metalness = 0.12, roughness = 0.41) {
  return new T.MeshStandardMaterial({ color, metalness, roughness });
}
const white = coat(0xe7eaf0),
  shell = coat(0xc7d1df, 0.24);
const joint = coat(0x3a475a, 0.32),
  bezel = coat(0x202d40, 0.27),
  screen = coat(0x10283a, 0.17, 0.23);
const paper = coat(0xfffcf0, 0.01, 0.67),
  metal = coat(0x8796a8, 0.38),
  ink = coat(0x69748c);
const eye = new T.MeshBasicMaterial({ color: 0xabf5ff }),
  glint = new T.MeshBasicMaterial({ color: 0xffffff });
const pass = coat(0x358969),
  fail = coat(0xb94c60),
  amber = coat(0xd59c39),
  idle = coat(0x8393a8);
function group(parent, x = 0, y = 0, z = 0) {
  const g = new T.Group();
  g.position.set(x, y, z);
  parent.add(g);
  return g;
}
function part(parent, geometry, material, x, y, z, w, h, d) {
  const mesh = new T.Mesh(geometry, material);
  mesh.position.set(x, y, z);
  mesh.scale.set(w, h, d);
  parent.add(mesh);
  return mesh;
}
const block = (p, m, x, y, z, w, h, d) => part(p, box, m, x, y, z, w, h, d);
const ball = (p, m, x, y, z, w, h, d) => part(p, sphere, m, x, y, z, w, h, d);
const cyl = (p, m, x, y, z, r, h) => part(p, tube, m, x, y, z, r, h, r);
function link(mesh, a, b, radius) {
  direction.subVectors(b, a);
  mesh.position.copy(a).addScaledVector(direction, 0.5);
  mesh.scale.set(radius, direction.length(), radius);
  mesh.quaternion.setFromUnitVectors(up, direction.normalize());
}
function rod(p, m, a, b, r) {
  const mesh = new T.Mesh(tube, m);
  p.add(mesh);
  link(mesh, a, b, r);
  return mesh;
}
const vec = (x, y, z) => new T.Vector3(x, y, z);
function openArm(body, side, enamel) {
  const shoulder = vec(side * 0.36, 1.04, 0.005),
    elbow = vec(0, 0, 0),
    wrist = vec(0, 0, 0);
  ball(body, enamel, shoulder.x, shoulder.y, shoulder.z, 0.113, 0.113, 0.113);
  const upper = new T.Mesh(tube, white),
    lower = new T.Mesh(tube, shell);
  const hinge = new T.Mesh(sphere, joint),
    hand = new T.Mesh(sphere, enamel);
  hinge.scale.setScalar(0.073);
  hand.scale.set(0.096, 0.09, 0.091);
  body.add(upper, lower, hinge, hand);
  return (x, y, z) => {
    wrist.set(x, y, z);
    elbow.set(
      (shoulder.x + x) * 0.5 + side * 0.115,
      Math.min(shoulder.y - 0.12, y + 0.02),
      (z + shoulder.z) * 0.5 - 0.08,
    );
    hinge.position.copy(elbow);
    hand.position.copy(wrist);
    link(upper, shoulder, elbow, 0.077);
    link(lower, elbow, wrist, 0.067);
  };
}
function shadowTexture() {
  const c = document.createElement('canvas');
  c.width = c.height = 96;
  const ctx = c.getContext('2d'),
    gradient = ctx.createRadialGradient(48, 48, 0, 48, 48, 47);
  gradient.addColorStop(0, 'rgba(37,39,65,.33)');
  gradient.addColorStop(0.52, 'rgba(37,39,65,.17)');
  gradient.addColorStop(1, 'rgba(37,39,65,0)');
  ctx.fillStyle = gradient;
  ctx.fillRect(0, 0, 96, 96);
  return new T.CanvasTexture(c);
}
function buildActor(kind, ground) {
  const scene = new T.Scene(),
    world = group(scene),
    body = group(world, -0.13, 0, 0);
  scene.add(new T.HemisphereLight(0xf7f9ff, 0xbab1bf, 1.7));
  const key = new T.DirectionalLight(0xfff7e9, 2.25);
  key.position.set(-3, 6, 5);
  scene.add(key);
  const rim = new T.DirectionalLight(0xc5dcff, 1.5);
  rim.position.set(4, 3, -2);
  scene.add(rim);
  const floor = new T.Mesh(new T.PlaneGeometry(2.4, 1.9), ground);
  floor.rotation.x = -Math.PI / 2;
  floor.position.set(0.06, -0.002, 0.18);
  world.add(floor);
  const enamel = coat(colors[kind], 0.23, 0.3);
  for (const side of [-1, 1]) {
    const x = side * 0.19;
    cyl(body, joint, x, 0.4, 0, 0.085, 0.3);
    block(body, white, x, 0.24, 0.02, 0.21, 0.24, 0.23);
    block(body, enamel, x, 0.12, 0.1, 0.27, 0.17, 0.43);
    block(body, joint, x, 0.057, 0.09, 0.28, 0.067, 0.44);
  }
  ball(body, joint, 0, 0.56, 0.002, 0.29, 0.15, 0.22);
  block(body, white, 0, 0.84, 0, 0.66, 0.51, 0.44);
  block(body, enamel, 0, 0.91, 0.224, 0.38, 0.113, 0.044);
  for (const x of [-0.095, 0, 0.095]) block(body, metal, x, 0.74, 0.222, 0.045, 0.038, 0.02);
  cyl(body, joint, 0, 1.135, 0, 0.115, 0.14);
  const head = group(body, 0, 1.4, 0);
  block(head, enamel, 0, 0.073, -0.016, 0.83, 0.58, 0.53);
  block(head, white, 0, 0.012, 0.037, 0.87, 0.56, 0.5);
  block(head, bezel, 0, 0.022, 0.259, 0.745, 0.408, 0.119);
  block(head, screen, 0, 0.019, 0.326, 0.65, 0.313, 0.042);
  for (const side of [-1, 1]) {
    const x = side * 0.173;
    ball(head, eye, x, 0.038, 0.355, 0.055, 0.073, 0.014);
    ball(head, glint, x - 0.011, 0.062, 0.37, 0.014, 0.018, 0.006);
    const ear = cyl(head, joint, side * 0.438, 0.035, -0.012, 0.13, 0.082);
    ear.rotation.z = Math.PI / 2;
    const cap = cyl(head, enamel, side * 0.485, 0.035, -0.012, 0.09, 0.039);
    cap.rotation.z = Math.PI / 2;
  }
  block(head, eye, 0, -0.065, 0.352, 0.095, 0.017, 0.009);
  rod(head, joint, vec(-0.145, 0.253, -0.03), vec(-0.21, 0.407, -0.065), 0.021);
  ball(head, enamel, -0.21, 0.421, -0.065, 0.067, 0.067, 0.067);
  const left = openArm(body, -1, enamel),
    right = openArm(body, 1, enamel);
  const props = group(world, -0.13, 0, 0);
  let animateProp;
  if (kind === 'synthesis') {
    const folio = group(props, 0.6, 0.83, 0.33);
    folio.rotation.set(-0.58, -0.16, -0.11);
    block(folio, metal, 0, 0, 0, 0.45, 0.55, 0.06);
    for (let i = 0; i < 3; i++) block(folio, paper, -i * 0.012, i * 0.011, 0.044 + i * 0.013, 0.4, 0.48, 0.018);
    const lines = [];
    for (let i = 0; i < 4; i++)
      lines.push(
        block(
          folio,
          i === 0 ? enamel : ink,
          -0.024,
          0.14 - i * 0.081,
          0.094,
          i === 0 ? 0.27 : 0.23,
          0.022,
          0.013,
        ),
      );
    rod(props, metal, vec(0.57, 0.13, 0.23), vec(0.58, 0.76, 0.29), 0.038);
    block(props, shell, 0.59, 0.09, 0.26, 0.44, 0.07, 0.28);
    const pencil = group(props);
    const barrel = cyl(pencil, enamel, 0, 0.106, 0, 0.029, 0.215);
    barrel.rotation.z = 0.07;
    ball(pencil, joint, 0, -0.013, 0, 0.021, 0.035, 0.021);
    animateProp = (work, phase) => {
      const angle = phase * 5.4,
        x = work ? 0.56 + 0.105 * Math.sin(angle) : 0.5,
        y = work ? 0.91 + 0.035 * Math.cos(angle * 2) : 0.83;
      pencil.position.set(x, y, 0.51);
      pencil.rotation.set(0.45, 0, -0.55);
      right(x + 0.052, y + 0.09, 0.5);
      left(-0.38, 0.84, 0.15);
      lines.forEach((m, i) => {
        m.scale.x =
          (i === 0 ? 0.27 : 0.23) *
          (work && i === Math.floor(phase * 2) % 4 ? 0.5 + 0.5 * Math.abs(Math.sin(angle)) : 1);
      });
    };
  } else if (kind === 'execution') {
    block(props, joint, 0.18, 0.55, 0.6, 0.89, 0.069, 0.52);
    const keyboard = group(props, 0.11, 0.6, 0.62);
    for (let i = 0; i < 6; i++)
      block(keyboard, i === 5 ? enamel : metal, -0.25 + i * 0.093, 0, 0.035, 0.07, 0.017, 0.13);
    const monitor = group(props, 0.5, 0.91, 0.46);
    monitor.rotation.set(-0.12, -0.34, 0);
    block(monitor, joint, 0, 0, 0, 0.57, 0.39, 0.055);
    block(monitor, screen, 0, 0, 0.033, 0.51, 0.335, 0.025);
    const pixels = [];
    for (let i = 0; i < 8; i++)
      pixels.push(
        block(
          monitor,
          idle,
          -0.177 + (i % 4) * 0.114,
          0.065 - Math.floor(i / 4) * 0.125,
          0.052,
          0.077,
          0.071,
          0.014,
        ),
      );
    cyl(props, metal, 0.48, 0.67, 0.44, 0.039, 0.22);
    animateProp = (work, phase, state) => {
      const tap = work ? Math.sin(phase * 10) : 0;
      left(-0.19, 0.674 + Math.max(0, tap) * 0.102, 0.67);
      right(0.3, 0.676 + Math.max(0, -tap) * 0.105, 0.65);
      for (const [i, light] of pixels.entries())
        light.material = i < state.checked ? (state.failed.includes(i + 1) ? fail : pass) : idle;
    };
  } else {
    block(props, shell, 0.52, 0.48, 0.36, 0.61, 0.07, 0.48);
    for (const x of [0.3, 0.74]) cyl(props, metal, x, 0.25, 0.32, 0.03, 0.45);
    block(props, paper, 0.52, 0.53, 0.38, 0.4, 0.022, 0.3);
    const mark = block(props, pass, 0.52, 0.549, 0.38, 0.16, 0.012, 0.09);
    const stamp = group(props, 0.51, 0.8, 0.37);
    const pad = block(stamp, enamel, 0, 0, 0, 0.23, 0.085, 0.19);
    cyl(stamp, metal, 0, 0.11, 0, 0.046, 0.15);
    ball(stamp, enamel, 0, 0.207, 0, 0.098, 0.065, 0.077);
    const slip = block(props, amber, -0.48, 0.79, 0.29, 0.23, 0.17, 0.022);
    animateProp = (work, phase, state) => {
      const deciding = work && state.kind === 'decide',
        sending = work && state.kind === 'feedback';
      let stampHeight = 0.9;
      if (deciding) {
        if (state.reduced) stampHeight = 0.72;
        else if (phase < 0.2) stampHeight += (0.07 * phase) / 0.2;
        else if (phase < 0.54) stampHeight = 0.97 - (0.385 * (phase - 0.2)) / 0.34;
        else if (phase < 0.73) stampHeight = 0.585;
        else stampHeight = 0.585 + 0.19 * Math.min(1, (phase - 0.73) / 0.38);
      }
      stamp.position.y = stampHeight;
      pad.material = !work
        ? enamel
        : state.branch === 'commit'
          ? pass
          : state.branch === 'repair'
            ? amber
            : fail;
      mark.material = pad.material;
      mark.visible = deciding && (state.reduced || phase >= 0.5);
      right(0.5, stamp.position.y + 0.17, 0.4);
      const reach = sending ? 0.18 * Math.sin(Math.min(1, phase / 1.15) * Math.PI) : 0;
      left(-0.4 - reach, 0.79 + reach * 0.7, 0.29 + reach * 0.75);
      slip.position.set(-0.43 - reach, 0.78 + reach * 0.7, 0.34 + reach * 0.75);
      slip.visible = sending;
    };
  }
  const camera = new T.PerspectiveCamera(28, 1, 0.1, 20);
  return {
    scene,
    camera,
    yaw: 0,
    pose(state) {
      const work = state.role === kind,
        phase = state.reduced ? 0.9 : state.elapsed / 1000;
      const beat = work && !state.reduced ? Math.sin(phase * (kind === 'execution' ? 8 : 4.6)) : 0;
      head.rotation.x = work ? 0.115 + 0.09 * beat : 0.025;
      head.rotation.y =
        (kind === 'synthesis' ? 0.26 : kind === 'execution' ? 0.16 : -0.09) + (work ? 0.115 * beat : 0);
      head.rotation.z = work ? 0.034 * beat : 0;
      body.rotation.z = work ? 0.021 * beat : 0;
      world.rotation.y = this.yaw + (work && !state.reduced ? 0.13 * Math.sin(phase * 2.5) : 0);
      animateProp(work, phase, state);
    },
  };
}
export function createResearchCrew(container) {
  const canvas = container.querySelector('.crew-canvas'),
    stationNodes = [...container.querySelectorAll('.station')];
  const renderer = new T.WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: 'low-power' });
  renderer.setPixelRatio(Math.min(2, Math.max(1.5, window.devicePixelRatio || 1)));
  renderer.setClearColor(0x000000, 0);
  renderer.setScissorTest(true);
  renderer.outputColorSpace = T.SRGBColorSpace;
  const ground = new T.MeshBasicMaterial({ map: shadowTexture(), transparent: true, depthWrite: false });
  const scenes = stationNodes.map((n) => buildActor(n.dataset.role, ground));
  let areas = [],
    state = null,
    lastKey = '',
    lastTime = -100,
    available = true;
  const note = container.querySelector('.orbit-note');
  function draw(next, force = false) {
    state = next;
    if (!state || !available || !areas.length) return;
    const key = [
      state.role,
      state.kind,
      state.j,
      state.branch,
      state.checked,
      state.failed.join(','),
      state.reduced,
    ].join('/');
    if (!force && key === lastKey && Math.abs(state.elapsed - lastTime) < 36) return;
    lastKey = key;
    lastTime = state.elapsed;
    areas.forEach((area, i) => {
      const actor = scenes[i];
      actor.pose(state);
      renderer.setViewport(area.x, area.y, area.w, area.h);
      renderer.setScissor(area.x, area.y, area.w, area.h);
      renderer.clear(true, true, true);
      renderer.render(actor.scene, actor.camera);
    });
    canvas.dataset.actor = state.role;
    canvas.dataset.phase = state.kind;
    canvas.dataset.attempt = state.j;
  }
  function measure() {
    const band = container.querySelector('.workstations').getBoundingClientRect();
    if (band.width < 1 || band.height < 1) return;
    renderer.setSize(Math.round(band.width), Math.round(band.height), false);
    areas = stationNodes.map((node, i) => {
      const box = node.querySelector('.desk').getBoundingClientRect(),
        camera = scenes[i].camera;
      const w = Math.max(1, Math.round(box.width)),
        h = Math.max(1, Math.round(box.height));
      camera.aspect = w / h;
      camera.position.set(1.62, 1.82, 3.88);
      const distance = Math.max(1, 0.9 / camera.aspect);
      camera.position.x *= distance;
      camera.position.z *= distance;
      camera.lookAt(0.04, 0.9, 0.12);
      camera.updateProjectionMatrix();
      return { x: Math.round(box.left - band.left), y: Math.round(band.bottom - box.bottom), w, h };
    });
    draw(state, true);
  }
  stationNodes.forEach((node, i) => {
    const desk = node.querySelector('.desk'),
      actor = scenes[i];
    let start = null,
      base = 0,
      dragged = false;
    const pointYaw = (y) => {
      actor.yaw = y;
      draw(state, true);
      canvas.dataset.angle = String(Math.round(y * 100));
    };
    desk.addEventListener('pointerdown', (e) => {
      if (!e.isPrimary || e.button !== 0) return;
      start = e.clientX;
      base = actor.yaw;
      dragged = false;
    });
    desk.addEventListener('pointermove', (e) => {
      if (start === null || !e.isPrimary) return;
      const delta = e.clientX - start;
      if (Math.abs(delta) > 5) {
        dragged = true;
        desk.setPointerCapture(e.pointerId);
      }
      if (dragged) pointYaw(base + delta * 0.019);
    });
    const release = () => {
      start = null;
    };
    desk.addEventListener('pointerup', release);
    desk.addEventListener('pointercancel', release);
    desk.addEventListener('pointerleave', (e) => {
      if (!desk.hasPointerCapture(e.pointerId)) release();
    });
    node.addEventListener(
      'click',
      (e) => {
        if (dragged) {
          dragged = false;
          e.preventDefault();
          e.stopImmediatePropagation();
        }
      },
      true,
    );
    node.addEventListener('keydown', (e) => {
      if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
      e.preventDefault();
      pointYaw(actor.yaw + (e.key === 'ArrowLeft' ? -0.23 : 0.23));
    });
  });
  canvas.addEventListener('webglcontextlost', (e) => {
    e.preventDefault();
    available = false;
    container.classList.remove('mode-3d');
    note.hidden = true;
  });
  canvas.addEventListener('webglcontextrestored', () => {
    available = true;
    container.classList.add('mode-3d');
    note.hidden = false;
    measure();
  });
  container.classList.add('mode-3d');
  note.hidden = false;
  new ResizeObserver(measure).observe(container.querySelector('.workstations'));
  measure();
  return { draw };
}
