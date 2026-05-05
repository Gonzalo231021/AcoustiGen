import * as THREE from 'three';
import { STLLoader } from 'three/addons/loaders/STLLoader.js';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';

// ── State ──────────────────────────────────────────────────────────────────

let state = {
  category: 'coffee_maker',
  hasFront:    false,
  hasBottom:   false,
  hasLeft:     true,
  hasRight:    true,
  hasTop:      true,
  doubleWall:  false,
  showHeatmap: true,
  recording: false,
  lastDownloadUrl: null,
};

let lastWallFactors = null;

let profiles = {};
let scene, camera, renderer, controls, currentMesh;

// ── Init ───────────────────────────────────────────────────────────────────

async function init() {
  await loadProfiles();
  initViewer();
  restoreState();
}

async function loadProfiles() {
  try {
    const res = await fetch('/api/profiles');
    profiles = await res.json();
    renderDeviceGrid();
  } catch (e) {
    console.error('Error cargando perfiles:', e);
  }
}

function renderDeviceGrid() {
  const grid = document.getElementById('device-grid');
  grid.innerHTML = '';
  for (const [key, p] of Object.entries(profiles)) {
    const card = document.createElement('div');
    card.className = 'device-card' + (key === state.category ? ' selected' : '');
    card.dataset.key = key;
    card.innerHTML = `
      <span class="device-emoji">${p.emoji}</span>
      <span class="device-name">${p.name}</span>
    `;
    card.addEventListener('click', () => selectDevice(key));
    grid.appendChild(card);
  }
  updateProfileInfo();
}

function selectDevice(key) {
  state.category = key;
  document.querySelectorAll('.device-card').forEach(c => {
    c.classList.toggle('selected', c.dataset.key === key);
  });

  const p = profiles[key];
  if (p) {
    document.getElementById('margin').value = p.recommended_margin;
    updateProfileInfo();
  }
  saveState();
}

function updateProfileInfo() {
  const p = profiles[state.category];
  if (!p) return;
  const el = document.getElementById('profile-info');
  el.textContent = `${p.description} · ${p.noise_level_db} dB típico`;
}

// ── Options toggles ────────────────────────────────────────────────────────

window.toggleOption = function(which) {
  const map = {
    front:  'hasFront',
    bottom: 'hasBottom',
    left:   'hasLeft',
    right:  'hasRight',
    top:    'hasTop',
  };
  const key = map[which];
  if (!key) return;
  state[key] = !state[key];
  document.getElementById('btn-' + which).classList.toggle('active', state[key]);
  saveState();
};

window.toggleDoubleWall = function() {
  state.doubleWall = !state.doubleWall;
  document.getElementById('btn-double-wall').classList.toggle('active', state.doubleWall);
  document.getElementById('double-wall-note').style.display = state.doubleWall ? 'block' : 'none';
  saveState();
};

window.toggleHeatmap = function() {
  state.showHeatmap = !state.showHeatmap;
  const btn = document.getElementById('btn-heatmap');
  btn.classList.toggle('active', state.showHeatmap);
  btn.textContent = state.showHeatmap ? '🌡 Mapa térmico' : '⬛ Sin mapa';
  document.getElementById('heatmap-legend').classList.toggle('visible', state.showHeatmap);
  if (currentMesh && lastWallFactors) {
    recolorMesh(currentMesh.geometry, state.showHeatmap ? lastWallFactors : null);
  }
};

// ── Generate ───────────────────────────────────────────────────────────────

window.generate = async function() {
  const btn = document.getElementById('btn-generate');
  const loading = document.getElementById('viewer-loading');
  const placeholder = document.getElementById('viewer-placeholder');

  const w = parseFloat(document.getElementById('obj-w').value);
  const h = parseFloat(document.getElementById('obj-h').value);
  const d = parseFloat(document.getElementById('obj-d').value);
  const wallT = parseFloat(document.getElementById('wall-t').value);
  const margin = parseFloat(document.getElementById('margin').value);

  if (!w || !h || !d || !wallT || !margin) {
    alert('Rellena todas las dimensiones.');
    return;
  }

  btn.disabled = true;
  btn.classList.add('loading');
  loading.classList.add('active');
  placeholder.style.display = 'none';

  try {
    const body = {
      object_width: w,
      object_height: h,
      object_depth: d,
      category: state.category,
      margin: margin,
      wall_thickness: wallT,
      has_front:   state.hasFront,
      has_bottom:  state.hasBottom,
      has_left:    state.hasLeft,
      has_right:   state.hasRight,
      has_top:     state.hasTop,
      double_wall: state.doubleWall,
    };

    const res = await fetch('/api/generate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });

    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || 'Error del servidor');
    }

    const data = await res.json();
    lastWallFactors = data.wall_factors || null;
    updateStats(data);
    loadSTL(data.download_url, lastWallFactors);
    state.lastDownloadUrl = data.download_url;

    const dlBtn = document.getElementById('btn-download');
    dlBtn.href = data.download_url;
    dlBtn.download = data.filename;
    dlBtn.classList.add('visible');

    saveState();
  } catch (e) {
    loading.classList.remove('active');
    placeholder.style.display = 'flex';
    alert('Error: ' + e.message);
  } finally {
    btn.disabled = false;
    btn.classList.remove('loading');
  }
};

function updateStats(data) {
  const s = data.stats;
  const n = data.noise_reduction;
  const p = data.profile;

  const dims = s.outer_dimensions_mm;
  document.getElementById('stat-dims').textContent =
    `${dims.width} × ${dims.height} × ${dims.depth}`;

  document.getElementById('stat-fil').textContent =
    `~${s.filament_g} g · ${s.print_time_h} h`;

  document.getElementById('stat-db').textContent =
    `${n.min_db}–${n.max_db} dB`;

  const freqEl = document.getElementById('stat-freqs');
  freqEl.innerHTML = p.dominant_frequencies
    .map(f => `<span class="pill">${f} Hz</span>`)
    .join('');
}

// ── 3D Viewer ──────────────────────────────────────────────────────────────

function initViewer() {
  const canvas = document.getElementById('viewer-canvas');
  const container = document.getElementById('viewer-container');

  scene = new THREE.Scene();
  scene.background = new THREE.Color(0x0d1117);

  const w = container.clientWidth;
  const h = container.clientHeight;

  camera = new THREE.PerspectiveCamera(45, w / h, 0.1, 50000);
  camera.position.set(500, 400, 500);

  renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
  renderer.setSize(w, h);
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.shadowMap.enabled = true;

  // Lights
  scene.add(new THREE.AmbientLight(0xffffff, 0.5));

  const key = new THREE.DirectionalLight(0xffffff, 0.9);
  key.position.set(600, 800, 600);
  key.castShadow = true;
  scene.add(key);

  const fill = new THREE.DirectionalLight(0x8899aa, 0.4);
  fill.position.set(-400, 200, -400);
  scene.add(fill);

  // Grid
  const grid = new THREE.GridHelper(2000, 40, 0x21262d, 0x1c2128);
  scene.add(grid);

  // Controls
  controls = new OrbitControls(camera, renderer.domElement);
  controls.autoRotate = true;
  controls.autoRotateSpeed = 1.2;
  controls.enableDamping = true;
  controls.dampingFactor = 0.06;
  controls.minDistance = 50;
  controls.maxDistance = 5000;

  // Resize
  const ro = new ResizeObserver(() => {
    const w = container.clientWidth;
    const h = container.clientHeight;
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    renderer.setSize(w, h);
  });
  ro.observe(container);

  function animate() {
    requestAnimationFrame(animate);
    controls.update();
    renderer.render(scene, camera);
  }
  animate();
}

// ── Heatmap coloring ───────────────────────────────────────────────────────

function applyHeatmap(geometry, wallFactors) {
  if (!geometry.attributes.normal) geometry.computeVertexNormals();

  const normals = geometry.attributes.normal.array;
  const count   = normals.length / 3;
  const colors  = new Float32Array(count * 3);

  // normal direction → wall factor
  const fMap = {
    px: wallFactors.right  ?? 1.0,
    nx: wallFactors.left   ?? 1.0,
    py: wallFactors.top    ?? 1.0,
    ny: wallFactors.bottom ?? 1.0,
    pz: wallFactors.back   ?? 1.0,
    nz: wallFactors.front  ?? 1.0,
  };

  const vals = Object.values(fMap);
  const minF = Math.min(...vals);
  const maxF = Math.max(...vals);
  const range = maxF - minF || 0.001;

  const tmp = new THREE.Color();
  for (let i = 0; i < count; i++) {
    const nx = normals[i*3], ny = normals[i*3+1], nz = normals[i*3+2];
    const ax = Math.abs(nx), ay = Math.abs(ny), az = Math.abs(nz);

    let factor;
    if (ax >= ay && ax >= az)      factor = nx > 0 ? fMap.px : fMap.nx;
    else if (ay >= ax && ay >= az) factor = ny > 0 ? fMap.py : fMap.ny;
    else                           factor = nz > 0 ? fMap.pz : fMap.nz;

    const t = (factor - minF) / range;
    tmp.setHSL(0.667 * (1 - t), 0.95, 0.48); // blue → green → red

    colors[i*3]   = tmp.r;
    colors[i*3+1] = tmp.g;
    colors[i*3+2] = tmp.b;
  }

  geometry.setAttribute('color', new THREE.BufferAttribute(colors, 3));
}

function recolorMesh(geometry, wallFactors) {
  if (wallFactors) {
    applyHeatmap(geometry, wallFactors);
    currentMesh.material.vertexColors = true;
    currentMesh.material.color.set(0xffffff);
  } else {
    geometry.deleteAttribute('color');
    currentMesh.material.vertexColors = false;
    currentMesh.material.color.set(0xe63946);
  }
  currentMesh.material.needsUpdate = true;
}

function loadSTL(url, wallFactors) {
  const loading = document.getElementById('viewer-loading');
  const hint    = document.getElementById('viewer-hint');
  const heatBtn = document.getElementById('btn-heatmap');
  const legend  = document.getElementById('heatmap-legend');
  loading.classList.add('active');

  const loader = new STLLoader();
  loader.load(
    url,
    (geometry) => {
      if (currentMesh) {
        scene.remove(currentMesh);
        currentMesh.geometry.dispose();
        currentMesh.material.dispose();
      }

      // Center geometry
      geometry.computeBoundingBox();
      const center = new THREE.Vector3();
      geometry.boundingBox.getCenter(center);
      geometry.translate(-center.x, 0, -center.z);

      // Sit on grid
      geometry.computeBoundingBox();
      geometry.translate(0, -geometry.boundingBox.min.y, 0);

      // Apply heatmap if active and factors available
      const useHeatmap = state.showHeatmap && wallFactors;
      if (useHeatmap) applyHeatmap(geometry, wallFactors);

      const material = new THREE.MeshPhongMaterial({
        color:        useHeatmap ? 0xffffff : 0xe63946,
        vertexColors: useHeatmap,
        specular:     0x222222,
        shininess:    35,
        side:         THREE.DoubleSide,
      });

      currentMesh = new THREE.Mesh(geometry, material);
      currentMesh.castShadow = true;
      scene.add(currentMesh);

      // Show heatmap controls
      heatBtn.style.display = 'block';
      heatBtn.classList.toggle('active', state.showHeatmap);
      heatBtn.textContent = state.showHeatmap ? '🌡 Mapa térmico' : '⬛ Sin mapa';
      legend.classList.toggle('visible', useHeatmap);

      // Fit camera
      geometry.computeBoundingBox();
      const size = new THREE.Vector3();
      geometry.boundingBox.getSize(size);
      const maxDim = Math.max(size.x, size.y, size.z);
      camera.position.set(maxDim * 1.6, maxDim * 1.1, maxDim * 1.6);
      controls.target.set(0, size.y * 0.4, 0);
      controls.update();

      loading.classList.remove('active');
      hint.style.display = 'block';
    },
    undefined,
    (err) => {
      console.error('Error cargando STL:', err);
      loading.classList.remove('active');
    }
  );
}

// ── Audio recording ────────────────────────────────────────────────────────

let mediaRecorder = null;
let audioChunks = [];

window.toggleRecording = async function() {
  if (state.recording) return;

  const btn = document.getElementById('btn-record');
  const label = document.getElementById('record-label');
  const status = document.getElementById('audio-status');

  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const ctx = new (window.AudioContext || window.webkitAudioContext)({ sampleRate: 44100 });
    const source = ctx.createMediaStreamSource(stream);

    // Use ScriptProcessor to capture raw PCM
    const bufferSize = 4096;
    const processor = ctx.createScriptProcessor(bufferSize, 1, 1);
    const samples = [];

    processor.onaudioprocess = (e) => {
      samples.push(...e.inputBuffer.getChannelData(0));
    };

    source.connect(processor);
    processor.connect(ctx.destination);

    state.recording = true;
    btn.classList.add('recording');
    label.textContent = 'Grabando…';
    status.textContent = '';

    // Record for 3 seconds
    let countdown = 3;
    status.textContent = `${countdown}s`;
    const interval = setInterval(() => {
      countdown--;
      status.textContent = countdown > 0 ? `${countdown}s` : '';
    }, 1000);

    await new Promise(r => setTimeout(r, 3000));
    clearInterval(interval);

    processor.disconnect();
    source.disconnect();
    stream.getTracks().forEach(t => t.stop());
    await ctx.close();

    state.recording = false;
    btn.classList.remove('recording');
    label.textContent = 'Procesando…';

    // Encode to WAV and send
    const wav = encodeWAV(samples, 44100);
    const blob = new Blob([wav], { type: 'audio/wav' });
    const form = new FormData();
    form.append('file', blob, 'recording.wav');

    const res = await fetch('/api/analyze-audio', { method: 'POST', body: form });
    const result = await res.json();

    if (result.dominant_frequencies_hz) {
      const freqs = result.dominant_frequencies_hz.slice(0, 3).map(f => `${f} Hz`).join(', ');
      label.textContent = 'Grabar 3s de ruido';
      status.textContent = `Detectado: ${freqs}`;
    } else {
      label.textContent = 'Grabar 3s de ruido';
      status.textContent = 'Sin frecuencias claras';
    }
  } catch (e) {
    state.recording = false;
    document.getElementById('btn-record').classList.remove('recording');
    label.textContent = 'Grabar 3s de ruido';
    status.textContent = 'Sin permiso de micrófono';
    console.error(e);
  }
};

function encodeWAV(samples, sampleRate) {
  const len = samples.length;
  const buf = new ArrayBuffer(44 + len * 2);
  const view = new DataView(buf);

  function ws(offset, str) {
    for (let i = 0; i < str.length; i++) view.setUint8(offset + i, str.charCodeAt(i));
  }

  ws(0, 'RIFF');
  view.setUint32(4, 36 + len * 2, true);
  ws(8, 'WAVE');
  ws(12, 'fmt ');
  view.setUint32(16, 16, true);       // chunk size
  view.setUint16(20, 1, true);        // PCM
  view.setUint16(22, 1, true);        // mono
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  ws(36, 'data');
  view.setUint32(40, len * 2, true);

  for (let i = 0; i < len; i++) {
    const s = Math.max(-1, Math.min(1, samples[i]));
    view.setInt16(44 + i * 2, s < 0 ? s * 0x8000 : s * 0x7FFF, true);
  }

  return buf;
}

// ── Persistence ────────────────────────────────────────────────────────────

function saveState() {
  const saved = {
    category:    state.category,
    hasFront:    state.hasFront,
    hasBottom:   state.hasBottom,
    hasLeft:     state.hasLeft,
    hasRight:    state.hasRight,
    hasTop:      state.hasTop,
    doubleWall:  state.doubleWall,
    showHeatmap: state.showHeatmap,
    w:     document.getElementById('obj-w')?.value,
    h:     document.getElementById('obj-h')?.value,
    d:     document.getElementById('obj-d')?.value,
    wallT: document.getElementById('wall-t')?.value,
    margin: document.getElementById('margin')?.value,
  };
  try { localStorage.setItem('acoustigen', JSON.stringify(saved)); } catch {}
}

function restoreState() {
  try {
    const saved = JSON.parse(localStorage.getItem('acoustigen') || '{}');
    if (saved.category && profiles[saved.category]) selectDevice(saved.category);
    if (saved.w)     document.getElementById('obj-w').value  = saved.w;
    if (saved.h)     document.getElementById('obj-h').value  = saved.h;
    if (saved.d)     document.getElementById('obj-d').value  = saved.d;
    if (saved.wallT) document.getElementById('wall-t').value = saved.wallT;
    if (saved.margin) document.getElementById('margin').value = saved.margin;

    const bools  = ['hasFront','hasBottom','hasLeft','hasRight','hasTop'];
    const btnMap = { hasFront:'front', hasBottom:'bottom', hasLeft:'left', hasRight:'right', hasTop:'top' };
    for (const k of bools) {
      if (saved[k] !== undefined) {
        state[k] = saved[k];
        document.getElementById('btn-' + btnMap[k])?.classList.toggle('active', saved[k]);
      }
    }

    if (saved.doubleWall !== undefined) {
      state.doubleWall = saved.doubleWall;
      document.getElementById('btn-double-wall')?.classList.toggle('active', saved.doubleWall);
      const note = document.getElementById('double-wall-note');
      if (note) note.style.display = saved.doubleWall ? 'block' : 'none';
    }
    if (saved.showHeatmap !== undefined) {
      state.showHeatmap = saved.showHeatmap;
    }
  } catch {}
}

// ── Auto-save on input changes ─────────────────────────────────────────────

['obj-w', 'obj-h', 'obj-d', 'wall-t', 'margin'].forEach(id => {
  document.getElementById(id)?.addEventListener('change', saveState);
});

// ── Photo identify ─────────────────────────────────────────────────────────

function initPhotoUpload() {
  const drop   = document.getElementById('photo-drop');
  const input  = document.getElementById('photo-input');
  const result = document.getElementById('identify-result');

  // Add preview img element inside the drop zone
  const img = document.createElement('img');
  img.className = 'photo-preview';
  img.id = 'photo-preview';
  drop.appendChild(img);

  input.addEventListener('change', () => {
    if (input.files[0]) handlePhotoFile(input.files[0]);
  });

  drop.addEventListener('dragover', e => { e.preventDefault(); drop.classList.add('drag-over'); });
  drop.addEventListener('dragleave', () => drop.classList.remove('drag-over'));
  drop.addEventListener('drop', e => {
    e.preventDefault();
    drop.classList.remove('drag-over');
    if (e.dataTransfer.files[0]) handlePhotoFile(e.dataTransfer.files[0]);
  });
}

async function handlePhotoFile(file) {
  const drop    = document.getElementById('photo-drop');
  const preview = document.getElementById('photo-preview');
  const result  = document.getElementById('identify-result');

  // Show preview
  const url = URL.createObjectURL(file);
  preview.src = url;
  drop.classList.add('has-image');

  // Show loading state
  result.style.display = 'flex';
  result.className = 'identify-result loading';
  result.innerHTML = '<div class="loading-spinner" style="width:14px;height:14px;border-color:var(--border);border-top-color:var(--muted)"></div> Identificando producto…';

  try {
    const form = new FormData();
    form.append('file', file);

    const res = await fetch('/api/identify', { method: 'POST', body: form });
    const data = await res.json();

    if (!res.ok) {
      showIdentifyError(data.detail || 'Error identificando el producto.');
      return;
    }

    showIdentifySuccess(data);

  } catch (e) {
    showIdentifyError('Error de red: ' + e.message);
  }
}

function showIdentifySuccess(data) {
  const result = document.getElementById('identify-result');
  result.style.display = 'block';
  result.className = 'identify-result success';

  const conf = data.confidence || 0;
  const confClass = conf >= 0.75 ? 'conf-high' : conf >= 0.45 ? 'conf-med' : 'conf-low';
  const confLabel = conf >= 0.75 ? 'alta' : conf >= 0.45 ? 'probable' : 'baja';

  let dimsHtml = '';
  if (data.dimensions_mm) {
    const d = data.dimensions_mm;
    dimsHtml = `<div class="identify-dims">
      📐 ${d.width} × ${d.height} × ${d.depth} mm
      <span style="font-size:10px;color:var(--muted);font-weight:400">
        ${data.web_search_used ? '(especificaciones oficiales)' : '(estimación por IA)'}
      </span>
    </div>`;
  } else {
    dimsHtml = `<div style="color:var(--muted);font-size:11px;margin-top:4px;">
      Dimensiones no encontradas — introdúcelas manualmente.
    </div>`;
  }

  const sourceHtml = data.source
    ? `<div class="identify-source">🔗 ${data.source}</div>`
    : '';

  result.innerHTML = `
    <div class="identify-product-name">
      ${data.brand} ${data.model}
      <span class="identify-confidence ${confClass}">confianza ${confLabel}</span>
    </div>
    ${dimsHtml}
    ${sourceHtml}
  `;

  // Auto-fill category
  if (data.category && profiles[data.category]) {
    selectDevice(data.category);
  }

  // Auto-fill dimensions
  if (data.dimensions_mm) {
    document.getElementById('obj-w').value = data.dimensions_mm.width;
    document.getElementById('obj-h').value = data.dimensions_mm.height;
    document.getElementById('obj-d').value = data.dimensions_mm.depth;
    saveState();
  }
}

function showIdentifyError(msg) {
  const result = document.getElementById('identify-result');
  result.style.display = 'block';
  result.className = 'identify-result error';
  result.innerHTML = `⚠️ ${msg}`;
}

// ── Boot ───────────────────────────────────────────────────────────────────

init();
initPhotoUpload();
