import React from 'react';
import {Composition} from 'remotion';
import {ArchitectureReel} from './compositions/ArchitectureReel';
import {sampleArchitectureProps} from './sampleProps';
import {ArchitectureReelProps} from './types';

const FPS = 30;

export const RemotionRoot: React.FC = () => {
  return (
    <Composition
      id="ArchitectureReel"
      component={ArchitectureReel}
      durationInFrames={Math.max(
        30,
        Math.ceil((sampleArchitectureProps.totalDurationMs / 1000) * FPS),
      )}
      fps={FPS}
      width={1080}
      height={1920}
      defaultProps={sampleArchitectureProps}
      calculateMetadata={({props}) => {
        const durationInFrames = Math.max(
          30,
          Math.ceil((props.totalDurationMs / 1000) * FPS),
        );
        return {
          durationInFrames,
          fps: FPS,
          width: 1080,
          height: 1920,
        };
      }}
    />
  );
};
