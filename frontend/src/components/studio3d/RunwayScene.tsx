import React, { useEffect, useMemo, useRef } from "react";
import { Canvas, useThree } from "@react-three/fiber";
import { ContactShadows, Environment, OrbitControls, useAnimations, useGLTF } from "@react-three/drei";
import * as THREE from "three";
import { AvatarConfig } from "../../types";

export type ModelAssetMode = "human" | "walk_rig";

interface RunwaySceneProps {
  config: AvatarConfig;
  cameraPreset: "front" | "side" | "back" | "free";
  modelMode: ModelAssetMode;
}

const CameraRig: React.FC<{ preset: RunwaySceneProps["cameraPreset"] }> = ({ preset }) => {
  const { camera } = useThree();
  useEffect(() => {
    if (preset === "front") camera.position.set(0, 1.35, 3.6);
    else if (preset === "side") camera.position.set(3.4, 1.35, 0.2);
    else if (preset === "back") camera.position.set(0, 1.35, -3.6);
    camera.lookAt(0, 0.92, 0);
  }, [preset, camera]);
  return null;
};

const RealisticHumanGLB: React.FC<{ config: AvatarConfig }> = ({ config }) => {
  const group = useRef<THREE.Group>(null);
  const { scene, animations } = useGLTF("/models/human_model.glb");
  const { actions, names } = useAnimations(animations, group);
  const heightScale = config.height_cm / 170;

  // Enable shadow casting cleanly on all meshes
  useEffect(() => {
    scene.traverse((obj) => {
      if ((obj as THREE.Mesh).isMesh) {
        obj.castShadow = true;
        obj.receiveShadow = true;
      }
    });
  }, [scene]);

  useEffect(() => {
    const activeClip = config.runway_walk
      ? names.find((n) => n.toLowerCase().includes("samba")) || names[0]
      : names.find((n) => n.toLowerCase().includes("tpose")) || names[0];
    Object.values(actions).forEach((a) => a?.fadeOut(0.25));
    if (activeClip && actions[activeClip]) {
      actions[activeClip]!.reset().fadeIn(0.25).play();
    }
  }, [actions, names, config.runway_walk]);

  return (
    <group ref={group} scale={[heightScale, heightScale, heightScale]} position={[0, 0, 0]}>
      <primitive object={scene} />
    </group>
  );
};

const WalkRigGLB: React.FC<{ config: AvatarConfig }> = ({ config }) => {
  const group = useRef<THREE.Group>(null);
  const { scene, animations } = useGLTF("/models/xbot.glb");
  const { actions, names } = useAnimations(animations, group);
  const heightScale = config.height_cm / 170;

  // Apply selected outfit colour palette cleanly to the articulated humanoid rig
  const primaryColor = useMemo(() => new THREE.Color(config.outfit_layer_hex), [config.outfit_layer_hex]);
  const secondaryColor = useMemo(() => new THREE.Color(config.outfit_bottom_hex), [config.outfit_bottom_hex]);

  useEffect(() => {
    let meshIdx = 0;
    scene.traverse((obj) => {
      if ((obj as THREE.Mesh).isMesh) {
        const mesh = obj as THREE.Mesh;
        mesh.castShadow = true;
        mesh.receiveShadow = true;
        const mat = mesh.material as THREE.MeshStandardMaterial;
        if (mat && "color" in mat) {
          mat.color = meshIdx === 0 ? primaryColor : secondaryColor;
          mat.roughness = 0.45;
          mat.metalness = 0.15;
          mat.needsUpdate = true;
        }
        meshIdx += 1;
      }
    });
  }, [scene, primaryColor, secondaryColor]);

  useEffect(() => {
    const targetName = config.runway_walk
      ? names.find((n) => n.toLowerCase() === "walk") || names[0]
      : names.find((n) => n.toLowerCase() === "idle") || names[0];
    Object.values(actions).forEach((a) => a?.fadeOut(0.25));
    if (targetName && actions[targetName]) {
      actions[targetName]!.reset().fadeIn(0.25).play();
    }
  }, [actions, names, config.runway_walk]);

  return (
    <group ref={group} scale={[heightScale, heightScale, heightScale]} position={[0, 0, 0]}>
      <primitive object={scene} />
    </group>
  );
};

export const RunwayScene: React.FC<RunwaySceneProps> = ({ config, cameraPreset, modelMode }) => {
  return (
    <div className="w-full h-[460px] sm:h-[520px] bg-ivory border border-stone relative overflow-hidden">
      <Canvas shadows camera={{ position: [0, 1.35, 3.6], fov: 38 }}>
        <color attach="background" args={["#F3EDE2"]} />
        <ambientLight intensity={0.7} />
        <directionalLight position={[4, 6, 4]} intensity={1.15} castShadow />
        <directionalLight position={[-4, 3, -3]} intensity={0.5} color="#EFE4D2" />
        <Environment preset="studio" />

        {/* Editorial Catwalk Runway Deck tinted subtly with selected outfit accent */}
        <mesh position={[0, -0.02, 0]} receiveShadow>
          <boxGeometry args={[2.0, 0.04, 10]} />
          <meshStandardMaterial color="#FAF7F2" roughness={0.35} />
        </mesh>
        <mesh position={[-1.02, -0.015, 0]}>
          <boxGeometry args={[0.04, 0.04, 10]} />
          <meshStandardMaterial color={config.outfit_layer_hex} roughness={0.55} />
        </mesh>
        <mesh position={[1.02, -0.015, 0]}>
          <boxGeometry args={[0.04, 0.04, 10]} />
          <meshStandardMaterial color={config.outfit_layer_hex} roughness={0.55} />
        </mesh>

        {modelMode === "human" ? (
          <RealisticHumanGLB config={config} />
        ) : (
          <WalkRigGLB config={config} />
        )}

        <ContactShadows position={[0, 0.001, 0]} opacity={0.35} scale={6} blur={2.4} />
        <CameraRig preset={cameraPreset} />
        <OrbitControls
          enablePan={false}
          minDistance={2.0}
          maxDistance={6.5}
          minPolarAngle={0.35}
          maxPolarAngle={Math.PI / 2.02}
          target={[0, 0.92, 0]}
        />
      </Canvas>
      <div className="absolute bottom-3 left-3 right-3 sm:right-auto px-2.5 py-1 bg-white/92 border border-stone text-[10px] uppercase tracking-[0.12em] text-charcoal/75">
        {modelMode === "human"
          ? "Real Rigged 3D Human GLB · Drag 360° · Scroll Zoom"
          : "Articulated Walk-Cycle Rig · Outfit Palette Applied · Drag 360°"}
      </div>
    </div>
  );
};

useGLTF.preload("/models/human_model.glb");
useGLTF.preload("/models/xbot.glb");
