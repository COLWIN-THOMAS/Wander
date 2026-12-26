'use client';

import { Canvas, useFrame, useThree } from '@react-three/fiber';
import { Line } from '@react-three/drei';
import { useMemo, useRef } from 'react';
import * as THREE from 'three';

const CITIES: Record<string, [number, number]> = {
  Delhi: [28.61, 77.21], Jaipur: [26.91, 75.79], Mumbai: [19.08, 72.88], Goa: [15.5, 73.83],
  Kochi: [9.93, 76.27], Leh: [34.15, 77.58], Varanasi: [25.32, 82.97], Udaipur: [24.59, 73.71],
  Rishikesh: [30.09, 78.27], Darjeeling: [27.04, 88.26], Bengaluru: [12.97, 77.59],
};
const ROUTES: [string, string][] = [
  ['Delhi', 'Leh'], ['Delhi', 'Varanasi'], ['Jaipur', 'Udaipur'], ['Mumbai', 'Goa'],
  ['Goa', 'Kochi'], ['Delhi', 'Rishikesh'], ['Varanasi', 'Darjeeling'], ['Bengaluru', 'Kochi'], ['Mumbai', 'Jaipur'],
];

function toVec(lat: number, lon: number, r = 1): THREE.Vector3 {
  const phi = THREE.MathUtils.degToRad(90 - lat);
  const theta = THREE.MathUtils.degToRad(lon + 180);
  return new THREE.Vector3(-r * Math.sin(phi) * Math.cos(theta), r * Math.cos(phi), r * Math.sin(phi) * Math.sin(theta));
}

// Deterministic hash noise: same globe every render, and keeps render pure.
function rand(n: number): number {
  const x = Math.sin(n * 12.9898 + 78.233) * 43758.5453;
  return x - Math.floor(x);
}

// Cheap layered-sine field: gives organic "landmass" patches without shipping map data.
function landField(v: THREE.Vector3): number {
  const { x, y, z } = v;
  return (
    Math.sin(x * 2.3 + Math.sin(y * 3.1 + 0.7)) * Math.cos(z * 2.6 + Math.sin(x * 1.9)) +
    0.55 * Math.sin(x * 5.3 + y * 4.1 - z * 3.7) +
    0.3 * Math.sin(y * 9.1 + z * 7.3)
  );
}

const dotVert = /* glsl */ `
  uniform float uSize;
  uniform float uPixelRatio;
  attribute float aRand;
  attribute float aLand;
  varying float vFacing;
  varying float vRand;
  varying float vLand;
  void main() {
    vec4 mv = modelViewMatrix * vec4(position, 1.0);
    vFacing = normalize(normalMatrix * normalize(position)).z;
    vRand = aRand;
    vLand = aLand;
    gl_PointSize = uSize * mix(0.55, 1.0, aLand) * (0.75 + aRand * 0.5) * uPixelRatio / -mv.z;
    gl_Position = projectionMatrix * mv;
  }
`;
const dotFrag = /* glsl */ `
  uniform float uTime;
  uniform vec3 uLand;
  uniform vec3 uSea;
  varying float vFacing;
  varying float vRand;
  varying float vLand;
  void main() {
    float d = length(gl_PointCoord - 0.5);
    if (d > 0.5) discard;
    float disc = smoothstep(0.5, 0.15, d);
    float facing = smoothstep(-0.15, 0.55, vFacing);
    float twinkle = 0.78 + 0.22 * sin(uTime * 1.4 + vRand * 40.0);
    vec3 col = mix(uSea, uLand, vLand);
    gl_FragColor = vec4(col, disc * facing * twinkle * mix(0.22, 0.95, vLand));
  }
`;
const atmoVert = /* glsl */ `
  varying vec3 vNormal;
  void main() {
    vNormal = normalize(normalMatrix * normal);
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;
const atmoFrag = /* glsl */ `
  uniform vec3 uColor;
  varying vec3 vNormal;
  void main() {
    float i = pow(0.72 - dot(vNormal, vec3(0.0, 0.0, 1.0)), 3.0);
    gl_FragColor = vec4(uColor, 1.0) * i;
  }
`;

function Dots() {
  const { gl } = useThree();
  const material = useRef<THREE.ShaderMaterial>(null);
  const geometry = useMemo(() => {
    const N = 9000;
    const pos: number[] = [];
    const seeds: number[] = [];
    const land: number[] = [];
    const golden = Math.PI * (3 - Math.sqrt(5));
    for (let i = 0; i < N; i++) {
      const y = 1 - (i / (N - 1)) * 2;
      const r = Math.sqrt(1 - y * y);
      const t = golden * i;
      const v = new THREE.Vector3(Math.cos(t) * r, y, Math.sin(t) * r);
      const isLand = landField(v) > 0.35;
      if (!isLand && rand(i) > 0.22) continue;
      pos.push(v.x, v.y, v.z);
      seeds.push(rand(i + 0.5));
      land.push(isLand ? 1 : 0);
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
    g.setAttribute('aRand', new THREE.Float32BufferAttribute(seeds, 1));
    g.setAttribute('aLand', new THREE.Float32BufferAttribute(land, 1));
    return g;
  }, []);
  const uniforms = useMemo(
    () => ({
      uTime: { value: 0 },
      uSize: { value: 26 },
      uPixelRatio: { value: Math.min(gl.getPixelRatio(), 2) },
      uLand: { value: new THREE.Color('#e9dfcb') },
      uSea: { value: new THREE.Color('#6f8f80') },
    }),
    [gl],
  );
  useFrame((_, dt) => { if (material.current) material.current.uniforms.uTime.value += dt; });
  return (
    <points geometry={geometry}>
      <shaderMaterial ref={material} vertexShader={dotVert} fragmentShader={dotFrag} uniforms={uniforms} transparent depthWrite={false} />
    </points>
  );
}

function Arc({ from, to, delay }: { from: [number, number]; to: [number, number]; delay: number }) {
  const points = useMemo(() => {
    const a = toVec(...from, 1.003);
    const b = toVec(...to, 1.003);
    const mid = a.clone().add(b).multiplyScalar(0.5);
    mid.normalize().multiplyScalar(1 + a.distanceTo(b) * 0.55);
    return new THREE.QuadraticBezierCurve3(a, mid, b).getPoints(60);
  }, [from, to]);
  const pulse = useRef<{ material: { dashOffset: number } }>(null);
  useFrame((_, dt) => {
    if (pulse.current) pulse.current.material.dashOffset -= dt * 0.35;
  });
  return (
    <>
      <Line points={points} color="#c9a46a" lineWidth={1} transparent opacity={0.18} />
      <Line
        ref={pulse as never}
        points={points}
        color="#f3d9a8"
        lineWidth={2}
        transparent
        opacity={0.95}
        dashed
        dashSize={0.12}
        gapSize={1.6}
        dashOffset={delay}
      />
    </>
  );
}

function City({ at }: { at: [number, number] }) {
  const ring = useRef<THREE.Mesh>(null);
  const pos = useMemo(() => toVec(...at, 1.004), [at]);
  const quat = useMemo(() => new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 0, 1), pos.clone().normalize()), [pos]);
  const phase = useMemo(() => rand(at[0] * 7 + at[1]) * 2, [at]);
  useFrame(({ clock }) => {
    if (!ring.current) return;
    const t = ((clock.elapsedTime + phase) % 2) / 2;
    ring.current.scale.setScalar(0.4 + t * 1.6);
    (ring.current.material as THREE.MeshBasicMaterial).opacity = 0.6 * (1 - t);
  });
  return (
    <group position={pos} quaternion={quat}>
      <mesh>
        <circleGeometry args={[0.009, 16]} />
        <meshBasicMaterial color="#f6e7c8" />
      </mesh>
      <mesh ref={ring}>
        <ringGeometry args={[0.014, 0.018, 32]} />
        <meshBasicMaterial color="#f3d9a8" transparent depthWrite={false} />
      </mesh>
    </group>
  );
}

function World({ align }: { align: 'right' | 'center' }) {
  const spin = useRef<THREE.Group>(null);
  const tilt = useRef<THREE.Group>(null);
  const { viewport, pointer } = useThree();
  // Face India toward the camera; the globe then sways around it instead of spinning away.
  const base = useMemo(() => {
    const v = toVec(22, 79);
    return { y: Math.atan2(-v.x, v.z), x: 0.38 };
  }, []);
  const atmoUniforms = useMemo(() => ({ uColor: { value: new THREE.Color('#8fc9a9') } }), []);
  useFrame(({ clock }, dt) => {
    if (!spin.current || !tilt.current) return;
    const t = clock.elapsedTime;
    const targetY = base.y + Math.sin(t * 0.09) * 0.55 + pointer.x * 0.25;
    const targetX = base.x + pointer.y * -0.12;
    spin.current.rotation.y = THREE.MathUtils.damp(spin.current.rotation.y, targetY, 2, dt);
    tilt.current.rotation.x = THREE.MathUtils.damp(tilt.current.rotation.x, targetX, 2, dt);
  });
  const wide = viewport.width > 6;
  const scale = wide ? Math.min(viewport.height * 0.42, 2.1) : Math.min(viewport.width * 0.46, 1.7);
  const x = align === 'right' && wide ? viewport.width * 0.2 : 0;
  const y = align === 'right' && !wide ? -viewport.height * 0.18 : 0;
  return (
    <group position={[x, y, 0]} scale={scale}>
      <mesh scale={1.18}>
        <sphereGeometry args={[1, 64, 64]} />
        <shaderMaterial vertexShader={atmoVert} fragmentShader={atmoFrag} uniforms={atmoUniforms} blending={THREE.AdditiveBlending} side={THREE.BackSide} transparent depthWrite={false} />
      </mesh>
      <group ref={tilt} rotation={[base.x, 0, 0]}>
        <group ref={spin} rotation={[0, base.y, 0]}>
          <mesh>
            <sphereGeometry args={[0.992, 64, 64]} />
            <meshBasicMaterial color="#0a1210" />
          </mesh>
          <Dots />
          {ROUTES.map(([a, b], i) => <Arc key={a + b} from={CITIES[a]} to={CITIES[b]} delay={i * 0.37} />)}
          {Object.entries(CITIES).map(([name, at]) => <City key={name} at={at} />)}
        </group>
      </group>
    </group>
  );
}

export default function Globe({ align = 'right' }: { align?: 'right' | 'center' }) {
  return (
    <Canvas
      camera={{ position: [0, 0, 5], fov: 45 }}
      dpr={[1, 2]}
      gl={{ antialias: true, alpha: true, powerPreference: 'high-performance' }}
      style={{ position: 'absolute', inset: 0 }}
      // Hero text sits above the canvas; listen on the body so the globe still follows the cursor.
      eventSource={document.body}
      eventPrefix="client"
      aria-hidden
    >
      <World align={align} />
    </Canvas>
  );
}
