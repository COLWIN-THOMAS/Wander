'use client';

// useFrame callbacks and ref callbacks run per animation frame / on mount, not during React render;
// the compiler-based lint can't tell them apart from render code.
/* eslint-disable react-hooks/refs, react-hooks/purity */

import { ContactShadows, Environment, Lightformer, RoundedBox } from '@react-three/drei';
import { Canvas, useFrame, useThree } from '@react-three/fiber';
import { useMemo, useRef } from 'react';
import * as THREE from 'three';

export type Mood = 'idle' | 'listening' | 'thinking' | 'speaking' | 'happy';

const EYE = new THREE.Color('#9ff3d4');
const EYE_THINK = new THREE.Color('#f3d9a8');
const SHELL = '#f5f2ec';

function glowTexture() {
  const c = document.createElement('canvas');
  c.width = c.height = 128;
  const g = c.getContext('2d')!;
  const grd = g.createRadialGradient(64, 64, 0, 64, 64, 64);
  grd.addColorStop(0, 'rgba(255,255,255,1)');
  grd.addColorStop(0.35, 'rgba(255,255,255,0.35)');
  grd.addColorStop(1, 'rgba(255,255,255,0)');
  g.fillStyle = grd;
  g.fillRect(0, 0, 128, 128);
  return new THREE.CanvasTexture(c);
}

function Bot({ mood, energy, waveKey }: { mood: Mood; energy: React.RefObject<number>; waveKey: number }) {
  const root = useRef<THREE.Group>(null);
  const head = useRef<THREE.Group>(null);
  const eyes = useRef<THREE.Group>(null);
  const eyeL = useRef<THREE.Mesh>(null);
  const eyeR = useRef<THREE.Mesh>(null);
  const bars = useRef<(THREE.Mesh | null)[]>([]);
  const antenna = useRef<THREE.Mesh>(null);
  const armR = useRef<THREE.Group>(null);
  const armL = useRef<THREE.Group>(null);
  const heart = useRef<THREE.Mesh>(null);
  const glowMap = useMemo(() => glowTexture(), []);
  const eyeColor = useRef(EYE.clone());
  const eyeMats = useRef<THREE.MeshBasicMaterial[]>([]);
  const glowMats = useRef<THREE.MeshBasicMaterial[]>([]);
  const addEyeMat = (i: number) => (m: THREE.MeshBasicMaterial | null) => { if (m) eyeMats.current[i] = m; };
  const addGlowMat = (i: number) => (m: THREE.MeshBasicMaterial | null) => { if (m) glowMats.current[i] = m; };
  const blink = useRef({ next: 2, t: -1 });
  const wave = useRef({ key: waveKey, start: -10 });
  const { pointer } = useThree();

  useFrame(({ clock }, dt) => {
    const t = clock.elapsedTime;
    // energy holds the time of the last spoken word; the mouth swells on each word and relaxes after
    const e = Math.exp(-(performance.now() - (energy.current ?? 0)) / 260);

    if (root.current) {
      root.current.position.y = Math.sin(t * 1.3) * 0.06;
      root.current.rotation.z = Math.sin(t * 0.7) * 0.02;
    }

    if (head.current) {
      const thinking = mood === 'thinking';
      const ty = thinking ? 0.25 + Math.sin(t * 0.8) * 0.1 : pointer.x * 0.28;
      const tx = thinking ? -0.18 : -pointer.y * 0.25 + (mood === 'listening' ? 0.05 : 0);
      const tz = mood === 'listening' ? 0.12 : mood === 'happy' ? Math.sin(t * 6) * 0.06 : 0;
      head.current.rotation.y = THREE.MathUtils.damp(head.current.rotation.y, ty, 4, dt);
      head.current.rotation.x = THREE.MathUtils.damp(head.current.rotation.x, tx, 4, dt);
      head.current.rotation.z = THREE.MathUtils.damp(head.current.rotation.z, tz, 4, dt);
    }

    // blinking
    const b = blink.current;
    if (t > b.next && b.t < 0) b.t = 0;
    let lid = 1;
    if (b.t >= 0) {
      b.t += dt;
      lid = Math.abs(Math.cos((b.t / 0.16) * Math.PI));
      if (b.t > 0.16) { b.t = -1; b.next = t + 2 + Math.random() * 3.5; lid = 1; }
    }
    const happy = mood === 'happy';
    const big = mood === 'listening' ? 1.15 + Math.sin(t * 4) * 0.04 : 1;
    for (const eye of [eyeL.current, eyeR.current]) {
      if (!eye) continue;
      eye.scale.y = THREE.MathUtils.damp(eye.scale.y, (happy ? 0.38 : big) * Math.max(lid, 0.08), 18, dt);
      eye.scale.x = THREE.MathUtils.damp(eye.scale.x, happy ? 1.15 : big, 10, dt);
    }
    if (eyes.current) {
      const lookX = mood === 'thinking' ? 0.07 : pointer.x * 0.05;
      const lookY = mood === 'thinking' ? 0.07 : happy ? 0.04 : pointer.y * 0.04;
      eyes.current.position.x = THREE.MathUtils.damp(eyes.current.position.x, lookX, 6, dt);
      eyes.current.position.y = THREE.MathUtils.damp(eyes.current.position.y, lookY, 6, dt);
    }
    const target = mood === 'thinking' ? EYE_THINK : EYE;
    const col = eyeColor.current.lerp(target, Math.min(1, dt * 4));
    for (const m of eyeMats.current) m.color.copy(col);
    for (const m of glowMats.current) {
      m.color.copy(col);
      m.opacity = 0.45 + (mood === 'speaking' ? e * 0.35 : 0) + Math.sin(t * 2) * 0.05;
    }

    // mouth: an equaliser while speaking, a calm line otherwise
    bars.current.forEach((bar, i) => {
      if (!bar) return;
      const talking = mood === 'speaking';
      // the mouth must stay inside the visor below the eyes: at most ~0.15 tall
      const h = talking ? 0.04 + (0.07 * e + 0.04) * Math.abs(Math.sin(t * 13 + i * 1.7)) * (1 - Math.abs(i - 2) * 0.15) : happy ? 0.05 : 0.035;
      bar.scale.y = THREE.MathUtils.damp(bar.scale.y, h / 0.1, 20, dt);
      bar.position.y = -0.24 + (happy ? -Math.abs(i - 2) * -0.012 : 0);
    });

    if (antenna.current) {
      const m = antenna.current.material as THREE.MeshBasicMaterial;
      const pulse = mood === 'thinking' ? 0.5 + 0.5 * Math.sin(t * 8) : mood === 'listening' ? 0.75 : 0.35 + 0.15 * Math.sin(t * 2);
      m.color.copy(col).multiplyScalar(0.6 + pulse);
      antenna.current.scale.setScalar(1 + pulse * 0.25);
    }
    if (heart.current) {
      (heart.current.material as THREE.MeshBasicMaterial).color.copy(col);
      heart.current.scale.setScalar(1 + Math.sin(t * 3.2) * 0.12 + (mood === 'speaking' ? e * 0.2 : 0));
    }

    // wave hello when waveKey changes
    if (wave.current.key !== waveKey) { wave.current = { key: waveKey, start: t }; }
    const since = t - wave.current.start;
    if (armR.current) {
      const waving = since < 2.6;
      const target = waving ? -2.5 + Math.sin(since * 9) * 0.35 : -0.18 + Math.sin(t * 1.3) * 0.04;
      armR.current.rotation.z = THREE.MathUtils.damp(armR.current.rotation.z, target, waving ? 9 : 4, dt);
    }
    if (armL.current) {
      const target = mood === 'thinking' ? 1.9 : 0.18 + Math.sin(t * 1.3 + 1) * 0.04;
      armL.current.rotation.z = THREE.MathUtils.damp(armL.current.rotation.z, target, 4, dt);
    }
  });

  return (
    <group ref={root}>
      {/* head */}
      <group ref={head} position={[0, 0.55, 0]}>
        <RoundedBox args={[1.7, 1.3, 1.35]} radius={0.5} smoothness={8}>
          <meshPhysicalMaterial color={SHELL} roughness={0.3} clearcoat={1} clearcoatRoughness={0.12} />
        </RoundedBox>
        <RoundedBox args={[1.36, 0.88, 0.2]} radius={0.3} smoothness={8} position={[0, -0.02, 0.6]}>
          <meshPhysicalMaterial color="#0a0e12" roughness={0.08} metalness={0.25} clearcoat={1} />
        </RoundedBox>
        <group ref={eyes}>
          <mesh ref={eyeL} position={[-0.27, 0.06, 0.715]}>
            <capsuleGeometry args={[0.085, 0.16, 8, 16]} />
            <meshBasicMaterial ref={addEyeMat(0)} color={EYE} toneMapped={false} />
          </mesh>
          <mesh ref={eyeR} position={[0.27, 0.06, 0.715]}>
            <capsuleGeometry args={[0.085, 0.16, 8, 16]} />
            <meshBasicMaterial ref={addEyeMat(1)} color={EYE} toneMapped={false} />
          </mesh>
          {[-0.27, 0.27].map((x, i) => (
            <mesh key={x} position={[x, 0.06, 0.72]}>
              <planeGeometry args={[0.75, 0.75]} />
              <meshBasicMaterial ref={addGlowMat(i)} map={glowMap} color={EYE} transparent opacity={0.5} depthWrite={false} blending={THREE.AdditiveBlending} toneMapped={false} />
            </mesh>
          ))}
        </group>
        {[0, 1, 2, 3, 4].map((i) => (
          <mesh key={i} ref={(m) => { bars.current[i] = m; }} position={[(i - 2) * 0.075, -0.24, 0.715]}>
            <boxGeometry args={[0.045, 0.1, 0.02]} />
            <meshBasicMaterial ref={addEyeMat(2 + i)} color={EYE} toneMapped={false} />
          </mesh>
        ))}
        {[-1, 1].map((s) => (
          <mesh key={s} position={[s * 0.46, -0.16, 0.712]}>
            <circleGeometry args={[0.07, 24]} />
            <meshBasicMaterial color="#ff9db0" transparent opacity={0.28} toneMapped={false} />
          </mesh>
        ))}
        {[-1, 1].map((s) => (
          <group key={s} position={[s * 0.9, 0, 0]} rotation={[0, 0, Math.PI / 2]}>
            <mesh>
              <cylinderGeometry args={[0.22, 0.22, 0.14, 32]} />
              <meshStandardMaterial color="#c9a46a" metalness={0.6} roughness={0.3} />
            </mesh>
            <mesh position={[0, s * 0.075, 0]}>
              <cylinderGeometry args={[0.12, 0.12, 0.02, 32]} />
              <meshBasicMaterial color="#e9dcc2" />
            </mesh>
          </group>
        ))}
        <mesh position={[0, 0.82, 0]}>
          <cylinderGeometry args={[0.025, 0.035, 0.32, 12]} />
          <meshStandardMaterial color="#9a9a96" metalness={0.7} roughness={0.3} />
        </mesh>
        <mesh ref={antenna} position={[0, 1.01, 0]}>
          <sphereGeometry args={[0.085, 24, 24]} />
          <meshBasicMaterial color={EYE} toneMapped={false} />
        </mesh>
      </group>

      {/* neck + body */}
      <mesh position={[0, -0.18, 0]}>
        <cylinderGeometry args={[0.2, 0.24, 0.2, 24]} />
        <meshStandardMaterial color="#2a2e33" roughness={0.5} />
      </mesh>
      <RoundedBox args={[1.08, 0.86, 0.82]} radius={0.36} smoothness={8} position={[0, -0.7, 0]}>
        <meshPhysicalMaterial color={SHELL} roughness={0.3} clearcoat={1} clearcoatRoughness={0.12} />
      </RoundedBox>
      <mesh position={[0, -0.62, 0.415]}>
        <circleGeometry args={[0.12, 32]} />
        <meshPhysicalMaterial color="#0a0e12" roughness={0.1} clearcoat={1} />
      </mesh>
      <mesh ref={heart} position={[0, -0.62, 0.42]}>
        <circleGeometry args={[0.055, 32]} />
        <meshBasicMaterial color={EYE} toneMapped={false} />
      </mesh>
      {[
        { side: 1, ref: armR },
        { side: -1, ref: armL },
      ].map(({ side, ref }) => (
        <group key={side} ref={ref} position={[side * 0.62, -0.42, 0]} rotation={[0, 0, side * 0.18]}>
          <mesh position={[0, -0.27, 0]}>
            <capsuleGeometry args={[0.12, 0.34, 8, 16]} />
            <meshPhysicalMaterial color={SHELL} roughness={0.3} clearcoat={1} />
          </mesh>
          <mesh position={[0, -0.5, 0]}>
            <sphereGeometry args={[0.1, 24, 24]} />
            <meshStandardMaterial color="#c9a46a" metalness={0.6} roughness={0.3} />
          </mesh>
        </group>
      ))}
    </group>
  );
}

export default function Robot({ mood, energy, waveKey }: { mood: Mood; energy: React.RefObject<number>; waveKey: number }) {
  return (
    <Canvas
      camera={{ position: [0, 0.1, 6.6], fov: 32 }}
      dpr={[1, 2]}
      gl={{ antialias: true, alpha: true }}
      style={{ position: 'absolute', inset: 0 }}
      eventSource={document.body}
      eventPrefix="client"
      aria-hidden
    >
      <ambientLight intensity={0.45} />
      <directionalLight position={[3, 4, 5]} intensity={1.6} />
      <directionalLight position={[-4, 2, -3]} intensity={0.9} color="#9fc9ff" />
      <Environment resolution={256}>
        <Lightformer form="rect" intensity={2.2} position={[0, 4, 3]} scale={[6, 2, 1]} />
        <Lightformer form="rect" intensity={1.2} color="#ffd9a8" position={[-4, 1, 2]} scale={[2, 4, 1]} />
        <Lightformer form="rect" intensity={1.4} color="#a8d8ff" position={[4, 0, -2]} scale={[2, 5, 1]} />
      </Environment>
      <Bot mood={mood} energy={energy} waveKey={waveKey} />
      <ContactShadows position={[0, -1.3, 0]} opacity={0.35} scale={5} blur={2.6} far={2} />
    </Canvas>
  );
}
