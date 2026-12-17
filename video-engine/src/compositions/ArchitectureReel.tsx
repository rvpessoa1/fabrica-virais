import React from 'react';
import {
  AbsoluteFill,
  Audio,
  Sequence,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import {ArchitectureReelProps} from '../types';
import {BlueprintBackground} from '../components/BlueprintBackground';
import {TopHud} from '../components/TopHud';
import {SceneRenderer} from '../components/SceneRenderer';
import {WordCaptions} from '../components/WordCaptions';

const TRANSITION_OVERLAP_FRAMES = 15;

export const ArchitectureReel: React.FC<ArchitectureReelProps> = ({
  channelName,
  accentColor,
  audioFile,
  musicFile,
  beats,
  captions,
  ctaText,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const currentMs = (frame / fps) * 1000;

  const foundIndex = beats.findIndex(
    (b) => currentMs >= b.startMs && currentMs < b.endMs,
  );
  const resolvedIndex =
    foundIndex !== -1
      ? foundIndex
      : currentMs >= (beats[beats.length - 1]?.endMs ?? 0)
        ? Math.max(0, beats.length - 1)
        : 0;

  const activeBeat = beats[resolvedIndex] ?? beats[0];

  return (
    <AbsoluteFill>
      <BlueprintBackground accentColor={accentColor} />

      {beats.map((beat, idx) => {
        const fromFrame = Math.round((beat.startMs / 1000) * fps);
        const rawDuration = Math.max(
          1,
          Math.round(((beat.endMs - beat.startMs) / 1000) * fps),
        );
        const isLast = idx === beats.length - 1;
        const durationFrames = isLast
          ? rawDuration
          : rawDuration + TRANSITION_OVERLAP_FRAMES;

        return (
          <Sequence
            key={beat.id}
            from={fromFrame}
            durationInFrames={durationFrames}
          >
            <SceneRenderer
              beat={beat}
              accentColor={accentColor}
              enableSfx={Boolean(audioFile)}
              isLastBeat={isLast}
            />
          </Sequence>
        );
      })}

      <TopHud
        channelName={channelName}
        sectionLabel={activeBeat?.sectionLabel ?? 'VIRAL'}
        accentColor={accentColor}
        totalBeats={beats.length}
        activeBeatIndex={resolvedIndex}
      />

      <WordCaptions captions={captions} accentColor={accentColor} />

      <div
        style={{
          position: 'absolute',
          bottom: 215,
          left: 0,
          right: 0,
          display: 'flex',
          justifyContent: 'center',
          zIndex: 35,
        }}
      >
        <div
          style={{
            backgroundColor: 'rgba(17,17,17,0.88)',
            border: `2px solid ${accentColor}`,
            padding: '8px 22px',
            color: '#FFFFFF',
            fontFamily: 'system-ui, sans-serif',
            fontWeight: 800,
            fontSize: 22,
            letterSpacing: 1.5,
            textTransform: 'uppercase',
          }}
        >
          {ctaText}
        </div>
      </div>

      {audioFile && <Audio src={staticFile(audioFile)} volume={1.0} />}
      {musicFile && <Audio src={staticFile(musicFile)} volume={0.075} loop />}
    </AbsoluteFill>
  );
};
