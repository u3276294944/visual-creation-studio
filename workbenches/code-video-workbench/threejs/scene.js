import {
  AmbientLight, Color, DirectionalLight, EdgesGeometry, Group, IcosahedronGeometry,
  LineBasicMaterial, LineSegments, Mesh, MeshStandardMaterial, PerspectiveCamera,
  Scene, TorusGeometry, WebGLRenderer,
} from 'three';

const scene = new Scene();
scene.background = new Color('#101827');

const renderer = new WebGLRenderer({antialias: true, preserveDrawingBuffer: true});
renderer.setPixelRatio(1);
document.body.append(renderer.domElement);

const camera = new PerspectiveCamera(37, 1, 0.1, 100);
camera.position.set(0, 0.65, 7.2);
camera.lookAt(0, 0, 0);

const geometry = new IcosahedronGeometry(1.25, 0);
const shape = new Mesh(geometry, new MeshStandardMaterial({
  color: '#36c6b8', roughness: 0.5, flatShading: true,
}));
const outline = new LineSegments(
  new EdgesGeometry(geometry),
  new LineBasicMaterial({color: '#b5fff1'}),
);
const crystal = new Group();
crystal.add(shape, outline);
scene.add(crystal);

const ring = new Mesh(
  new TorusGeometry(1.86, 0.025, 12, 128),
  new MeshStandardMaterial({color: '#ffc66d', emissive: '#8a491e', roughness: 0.4}),
);
scene.add(ring, new AmbientLight('#e2eeff', 1.3));
const key = new DirectionalLight('#ffffff', 3);
key.position.set(4, 5, 3);
scene.add(key);

function resize() {
  camera.aspect = window.innerWidth / window.innerHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(window.innerWidth, window.innerHeight);
}
resize();
window.addEventListener('resize', resize);

function drawFrame(time) {
  crystal.rotation.set(0.35 + time * Math.PI, time * Math.PI, -0.17);
  ring.rotation.set(0.7, time * Math.PI, 0.25);
  renderer.render(scene, camera);
}

const exporting = new URLSearchParams(location.search).has('export');
if (exporting) {
  window.renderFrame = (time) => {
    drawFrame(time);
    return renderer.domElement.toDataURL('image/png').split(',')[1];
  };
  drawFrame(0);
} else {
  const start = performance.now();
  renderer.setAnimationLoop((now) => drawFrame((now - start) / 1000));
}
