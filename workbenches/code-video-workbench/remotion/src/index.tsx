import {ThreeCanvas} from '@remotion/three';
import {
  AbsoluteFill, Composition, interpolate, registerRoot, useCurrentFrame,
} from 'remotion';

function SmokeVideo() {
  const frame = useCurrentFrame();
  const angle = (frame / 48) * Math.PI * 2;
  const progress = interpolate(frame, [0, 47], [0, 100]);
  return (
    <AbsoluteFill style={{backgroundColor: '#101827', color: '#f3f6fc'}}>
      <ThreeCanvas
        width={1280}
        height={720}
        camera={{position: [0, 0, 5], fov: 40}}
      >
        <ambientLight intensity={1.65} />
        <directionalLight position={[3, 5, 4]} intensity={3} />
        <mesh position={[0, -0.25, 0]} rotation={[0.36, angle, 0.2]}>
          <octahedronGeometry args={[1, 0]} />
          <meshStandardMaterial color="#44cfbe" roughness={0.45} flatShading />
        </mesh>
      </ThreeCanvas>
      <AbsoluteFill style={{fontFamily: 'PingFang SC, sans-serif', padding: 64}}>
        <div style={{fontSize: 51, fontWeight: 600}}>三维动效</div>
        <div style={{
          position: 'absolute', left: 64, right: 64, bottom: 64, height: 4,
          overflow: 'hidden', borderRadius: 4, background: '#30466b',
        }}>
          <div style={{width: String(progress) + '%', height: '100%', background: '#ffce73'}} />
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
}

function RemotionRoot() {
  return (
    <>
      <Composition
        id="Smoke"
        component={SmokeVideo}
        durationInFrames={48}
        fps={24}
        width={1280}
        height={720}
      />
    </>
  );
}

registerRoot(RemotionRoot);
