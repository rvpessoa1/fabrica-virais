import React from 'react';
import {AbsoluteFill, interpolate, useCurrentFrame} from 'remotion';

interface BlueprintBackgroundProps {
  accentColor: string;
}

export const BlueprintBackground: React.FC<BlueprintBackgroundProps> = ({
  accentColor,
}) => {
  const frame = useCurrentFrame();
  const drift = interpolate(frame, [0, 1800], [0, -60], {
    extrapolateRight: 'clamp',
  });

  return (
    <AbsoluteFill
      style={{
        backgroundColor: '#0D1017',
        overflow: 'hidden',
      }}
    >
      {/* Minor architectural grid */}
      <AbsoluteFill
        style={{
          backgroundImage:
            'linear-gradient(to right, rgba(255,255,255,0.035) 1px, transparent 1px), linear-gradient(to bottom, rgba(255,255,255,0.035) 1px, transparent 1px)',
          backgroundSize: '36px 36px',
          transform: `translateY(${drift}px)`,
        }}
      />

      {/* Major architectural grid */}
      <AbsoluteFill
        style={{
          backgroundImage:
            'linear-gradient(to right, rgba(255,255,255,0.08) 1px, transparent 1px), linear-gradient(to bottom, rgba(255,255,255,0.08) 1px, transparent 1px)',
          backgroundSize: '180px 180px',
          transform: `translateY(${drift}px)`,
        }}
      />

      {/* Subtle corner radial glow */}
      <AbsoluteFill
        style={{
          background: `radial-gradient(circle at 80% 15%, ${accentColor}22 0%, transparent 52%)`,
        }}
      />

      {/* Architectural frame border */}
      <div
        style={{
          position: 'absolute',
          inset: 28,
          border: '1px solid rgba(255,255,255,0.1)',
          pointerEvents: 'none',
        }}
      />
    </AbsoluteFill>
  );
};
