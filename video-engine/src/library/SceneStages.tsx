import React from 'react';
import {AbsoluteFill, interpolate, useCurrentFrame} from 'remotion';

export type StageEnvironment =
  | 'blueprint_studio'
  | 'construction_site'
  | 'roman_site'
  | 'gothic_cathedral';

interface SceneStageProps {
  environment: StageEnvironment;
  accentColor: string;
}

export const SceneStage: React.FC<SceneStageProps> = ({
  environment,
  accentColor,
}) => {
  const frame = useCurrentFrame();
  const subtleDrift = interpolate(frame, [0, 300], [0, -18], {
    extrapolateRight: 'clamp',
  });

  if (environment === 'construction_site') {
    return (
      <AbsoluteFill style={{backgroundColor: '#1E293B', overflow: 'hidden'}}>
        {/* Ceu estilizado de obra */}
        <AbsoluteFill
          style={{
            background:
              'linear-gradient(180deg, #0F172A 0%, #1E3A5F 48%, #334155 72%, #1E293B 100%)',
          }}
        />
        {/* Silhueta de guindaste */}
        <svg
          width="1080"
          height="1920"
          viewBox="0 0 1080 1920"
          style={{position: 'absolute', opacity: 0.25, transform: `translateX(${subtleDrift}px)`}}
        >
          <line x1="830" y1="280" x2="830" y2="1280" stroke="#FACC15" strokeWidth="14" />
          <line x1="280" y1="360" x2="960" y2="360" stroke="#FACC15" strokeWidth="12" />
          <line x1="830" y1="280" x2="280" y2="360" stroke="#FACC15" strokeWidth="5" />
          <line x1="460" y1="360" x2="460" y2="620" stroke="#FFFFFF" strokeWidth="4" />
        </svg>
        {/* Piso 2.5D de canteiro */}
        <div
          style={{
            position: 'absolute',
            bottom: 0,
            left: 0,
            right: 0,
            height: 660,
            background: 'linear-gradient(180deg, #475569 0%, #1E293B 100%)',
            borderTop: `6px solid ${accentColor}`,
          }}
        />
        <div
          style={{
            position: 'absolute',
            bottom: 0,
            left: 0,
            right: 0,
            height: 660,
            backgroundImage:
              'linear-gradient(to right, rgba(255,255,255,0.06) 2px, transparent 2px)',
            backgroundSize: '110px 110px',
            transform: 'perspective(500px) rotateX(45deg)',
            transformOrigin: 'bottom',
          }}
        />
      </AbsoluteFill>
    );
  }

  if (environment === 'roman_site' || environment === 'gothic_cathedral') {
    const isRoman = environment === 'roman_site';
    return (
      <AbsoluteFill
        style={{
          background: isRoman
            ? 'linear-gradient(180deg, #1E1B24 0%, #3F2E26 58%, #1C1917 100%)'
            : 'linear-gradient(180deg, #0F172A 0%, #1E293B 60%, #090D16 100%)',
          overflow: 'hidden',
        }}
      >
        {/* Raios arquitetonicos */}
        <AbsoluteFill
          style={{
            background: `radial-gradient(circle at 50% 28%, ${accentColor}33 0%, transparent 58%)`,
          }}
        />
        {/* Silhuetas de colunas ou arcos ao fundo */}
        <svg
          width="1080"
          height="1920"
          viewBox="0 0 1080 1920"
          style={{position: 'absolute', opacity: 0.16}}
        >
          {isRoman ? (
            <>
              {[130, 320, 700, 890].map((x) => (
                <rect key={x} x={x} y="320" width="54" height="940" fill="#FDE68A" rx="6" />
              ))}
              <rect x="80" y="275" width="920" height="50" fill="#FDE68A" />
            </>
          ) : (
            <>
              <path
                d="M 160 1260 L 160 560 Q 540 160 920 560 L 920 1260"
                fill="none"
                stroke="#93C5FD"
                strokeWidth="20"
              />
              <path
                d="M 280 1260 L 280 650 Q 540 320 800 650 L 800 1260"
                fill="none"
                stroke="#93C5FD"
                strokeWidth="12"
              />
            </>
          )}
        </svg>
        {/* Piso polido refletivo estilo 2.5D */}
        <div
          style={{
            position: 'absolute',
            bottom: 0,
            left: 0,
            right: 0,
            height: 640,
            background: isRoman
              ? 'linear-gradient(180deg, #44403C 0%, #1C1917 100%)'
              : 'linear-gradient(180deg, #1E3A5F 0%, #0F172A 100%)',
            borderTop: '4px solid rgba(255,255,255,0.22)',
          }}
        />
      </AbsoluteFill>
    );
  }

  // Default: blueprint_studio (escritorio tecnico iluminado estilo Rick Clips / Arquitetura)
  return (
    <AbsoluteFill
      style={{
        background: 'linear-gradient(180deg, #162238 0%, #274066 58%, #1B2C4A 100%)',
        overflow: 'hidden',
      }}
    >
      {/* Parede de projeto com grade blueprint */}
      <AbsoluteFill
        style={{
          backgroundImage:
            'linear-gradient(to right, rgba(255,255,255,0.07) 1px, transparent 1px), linear-gradient(to bottom, rgba(255,255,255,0.07) 1px, transparent 1px)',
          backgroundSize: '42px 42px',
          transform: `translateY(${subtleDrift}px)`,
        }}
      />
      {/* Holofotes suaves de teto no estudio tecnico */}
      <div
        style={{
          position: 'absolute',
          top: -80,
          left: 80,
          width: 420,
          height: 280,
          borderRadius: '50%',
          background: 'radial-gradient(circle, rgba(255,255,255,0.16) 0%, transparent 70%)',
        }}
      />
      <div
        style={{
          position: 'absolute',
          top: -80,
          right: 80,
          width: 420,
          height: 280,
          borderRadius: '50%',
          background: 'radial-gradient(circle, rgba(255,255,255,0.16) 0%, transparent 70%)',
        }}
      />
      {/* Piso azul envernizado estilo 3D */}
      <div
        style={{
          position: 'absolute',
          bottom: 0,
          left: 0,
          right: 0,
          height: 640,
          background: 'linear-gradient(180deg, #1D4ED8 0%, #0F172A 100%)',
          opacity: 0.45,
          borderTop: '4px solid rgba(255,255,255,0.25)',
        }}
      />
    </AbsoluteFill>
  );
};
