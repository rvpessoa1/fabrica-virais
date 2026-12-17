import React from 'react';
import {spring, useCurrentFrame, useVideoConfig} from 'remotion';

interface TopHudProps {
  channelName: string;
  sectionLabel: string;
  accentColor: string;
  totalBeats: number;
  activeBeatIndex: number;
}

export const TopHud: React.FC<TopHudProps> = ({
  channelName,
  sectionLabel,
  accentColor,
  totalBeats,
  activeBeatIndex,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const enter = spring({frame, fps, config: {damping: 18}});

  return (
    <div
      style={{
        position: 'absolute',
        top: 120,
        left: 48,
        right: 48,
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'flex-start',
        zIndex: 30,
        transform: `translateY(${(1 - enter) * -20}px)`,
        opacity: enter,
      }}
    >
      {/* Left: Channel + dynamic section badge */}
      <div
        style={{
          display: 'flex',
          flexDirection: 'column',
          gap: 8,
          transform: 'rotate(-2deg)',
        }}
      >
        <div
          style={{
            backgroundColor: '#111111',
            color: '#FFFFFF',
            padding: '8px 16px',
            fontFamily: 'Impact, Arial Black, sans-serif',
            fontSize: 24,
            letterSpacing: 1.5,
            border: '2px solid #FFFFFF',
            boxShadow: `6px 6px 0px ${accentColor}`,
            textTransform: 'uppercase',
          }}
        >
          {channelName}
        </div>
        <div
          style={{
            alignSelf: 'flex-start',
            backgroundColor: accentColor,
            color: '#FFFFFF',
            padding: '5px 14px',
            fontFamily: 'system-ui, -apple-system, sans-serif',
            fontWeight: 900,
            fontSize: 20,
            letterSpacing: 1.4,
            textTransform: 'uppercase',
            boxShadow: '4px 4px 0px #000000',
          }}
        >
          {sectionLabel}
        </div>
      </div>

      {/* Right: Segmented progress bar */}
      <div
        style={{
          display: 'flex',
          gap: 6,
          paddingTop: 10,
        }}
      >
        {Array.from({length: totalBeats}).map((_, idx) => {
          const isFilled = idx <= activeBeatIndex;
          return (
            <div
              key={idx}
              style={{
                width: totalBeats > 8 ? 22 : 28,
                height: 10,
                backgroundColor: isFilled
                  ? accentColor
                  : 'rgba(255, 255, 255, 0.2)',
                border: '1px solid rgba(255,255,255,0.25)',
                transition: 'background-color 0.2s',
              }}
            />
          );
        })}
      </div>
    </div>
  );
};
