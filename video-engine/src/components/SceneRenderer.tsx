import React from 'react';
import {
  AbsoluteFill,
  Audio,
  Img,
  Sequence,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import {TimelineBeat} from '../types';
import {easeProgress, easeRange} from '../library/easing';
import {ArchitecturalDrawing} from '../library/ArchitecturalDrawings';
import {SceneStage} from '../library/SceneStages';

interface SceneRendererProps {
  beat: TimelineBeat;
  accentColor: string;
  enableSfx?: boolean;
  isLastBeat?: boolean;
}

const TRANSITION_FRAMES = 15;
const SUB_TAKE_FRAMES = 96; // ~3.2s por angulo de foto dentro da mesma cena

export const SceneRenderer: React.FC<SceneRendererProps> = ({
  beat,
  accentColor,
  enableSfx = false,
  isLastBeat = false,
}) => {
  const frame = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();

  // Cross-dissolve + zoom suave na entrada e saida da cena
  const enterP = easeProgress(frame, 0, TRANSITION_FRAMES, 'freio_longo');
  const exitStart = Math.max(TRANSITION_FRAMES + 1, durationInFrames - TRANSITION_FRAMES);
  const exitP = isLastBeat
    ? 0
    : easeProgress(frame, exitStart, durationInFrames, 'geo_all_day');
  const sceneOpacity = Math.min(enterP, 1 - exitP);

  const cardPop = easeProgress(frame, 2, 16, 'overshoot');
  const slideY = easeRange(frame, 0, 16, 34, 0, 'freio_longo');

  const motion = beat.cameraMotion ?? 'push_in';
  let camScale = 1;
  let camX = 0;
  if (motion === 'push_in') {
    camScale = easeRange(frame, 0, durationInFrames, 1.0, 1.06, 'linear');
  } else if (motion === 'crash_zoom') {
    camScale = easeRange(frame, 0, Math.min(16, durationInFrames), 1.11, 1.01, 'freio_longo');
  } else if (motion === 'pan_left') {
    camScale = 1.04;
    camX = easeRange(frame, 0, durationInFrames, 20, -20, 'geo_all_day');
  } else if (motion === 'pan_right') {
    camScale = 1.04;
    camX = easeRange(frame, 0, durationInFrames, -20, 20, 'geo_all_day');
  }

  const stageEnv = beat.stage ?? 'blueprint_studio';

  // Galeria multi-foto com cross-fade fluido ao longo da fala
  const gallery =
    beat.galleryFiles && beat.galleryFiles.length > 0
      ? beat.galleryFiles
      : beat.imageFile
        ? [beat.imageFile]
        : [];

  const renderFluidPhotoShowcase = (fullBleed: boolean) => {
    if (gallery.length === 0) return null;
    const subIdx = Math.floor(frame / SUB_TAKE_FRAMES) % gallery.length;
    const prevIdx = (subIdx - 1 + gallery.length) % gallery.length;
    const subFrame = frame % SUB_TAKE_FRAMES;
    const blend =
      frame < SUB_TAKE_FRAMES || gallery.length === 1
        ? 1
        : easeProgress(subFrame, 0, 18, 'geo_all_day');

    const renderLayer = (file: string, keySuffix: string, idx: number, opacity: number) => {
      const dir = idx % 2 === 0 ? 1 : -1;
      const zoom = easeRange(subFrame, 0, SUB_TAKE_FRAMES, 1.03, 1.14, 'linear');
      const panX = easeRange(subFrame, 0, SUB_TAKE_FRAMES, -18 * dir, 18 * dir, 'geo_all_day');
      const panY = easeRange(subFrame, 0, SUB_TAKE_FRAMES, 10 * dir, -10 * dir, 'geo_all_day');

      return (
        <AbsoluteFill key={`${file}-${keySuffix}`} style={{opacity, overflow: 'hidden'}}>
          <Img
            src={staticFile(file)}
            style={{
              width: '100%',
              height: '100%',
              objectFit: 'cover',
              objectPosition: 'center 22%',
              transform: `scale(${zoom}) translate(${panX}px, ${panY}px)`,
              filter: fullBleed ? 'contrast(1.06) brightness(0.76)' : 'contrast(1.05)',
            }}
          />
        </AbsoluteFill>
      );
    };

    if (fullBleed) {
      return (
        <AbsoluteFill style={{overflow: 'hidden'}}>
          {blend < 1 && renderLayer(gallery[prevIdx], 'prev', prevIdx, 1 - blend)}
          {renderLayer(gallery[subIdx], 'curr', subIdx, blend)}
          <AbsoluteFill
            style={{
              background:
                'linear-gradient(180deg, rgba(13,16,23,0.72) 0%, rgba(13,16,23,0.22) 44%, rgba(13,16,23,0.9) 100%)',
            }}
          />
        </AbsoluteFill>
      );
    }

    const tiltDeg = subIdx % 2 === 0 ? -1.1 : 1.1;
    return (
      <div
        style={{
          position: 'absolute',
          top: 235,
          left: '50%',
          width: 820,
          height: 465,
          borderRadius: 18,
          overflow: 'hidden',
          border: '3px solid rgba(255,255,255,0.9)',
          boxShadow: `0 20px 42px rgba(0,0,0,0.65), 10px 10px 0px ${accentColor}`,
          transform: `translateX(-50%) translateY(${slideY}px) scale(${cardPop}) rotate(${tiltDeg}deg)`,
          zIndex: 14,
          backgroundColor: '#0F172A',
        }}
      >
        {blend < 1 && renderLayer(gallery[prevIdx], 'card-prev', prevIdx, 1 - blend)}
        {renderLayer(gallery[subIdx], 'card-curr', subIdx, blend)}
        {/* Brilho sutil de transicao de lente */}
        {blend < 1 && (
          <AbsoluteFill
            style={{
              background:
                'linear-gradient(120deg, transparent 30%, rgba(255,255,255,0.18) 50%, transparent 70%)',
              opacity: Math.sin(blend * Math.PI),
            }}
          />
        )}
      </div>
    );
  };

  // Usa cutout 2.5D apenas no primeiro sub-take quando disponivel; depois alterna para galeria de fotos reais!
  const showCutoutNow =
    Boolean(beat.cutoutFile) &&
    beat.visualStyle !== 'ken_burns' &&
    !beat.drawing &&
    (gallery.length <= 1 || frame < SUB_TAKE_FRAMES);

  const hasVisualBox =
    Boolean(beat.drawing) ||
    showCutoutNow ||
    (gallery.length > 0 && beat.visualStyle !== 'ken_burns');

  return (
    <AbsoluteFill
      style={{
        opacity: sceneOpacity,
        transform: `scale(${camScale + exitP * 0.03}) translateX(${camX}px)`,
      }}
    >
      {gallery.length > 0 && beat.visualStyle === 'ken_burns' ? (
        renderFluidPhotoShowcase(true)
      ) : (
        <>
          <SceneStage environment={stageEnv} accentColor={accentColor} />
          {/* Fundo atmosferico desfocado da foto atual para dar profundidade */}
          {gallery.length > 0 && (
            <AbsoluteFill style={{opacity: 0.16, overflow: 'hidden'}}>
              <Img
                src={staticFile(gallery[Math.floor(frame / SUB_TAKE_FRAMES) % gallery.length])}
                style={{
                  width: '100%',
                  height: '100%',
                  objectFit: 'cover',
                  filter: 'blur(26px) saturate(1.2)',
                  transform: 'scale(1.15)',
                }}
              />
            </AbsoluteFill>
          )}
        </>
      )}

      {showCutoutNow && beat.cutoutFile && (
        <div
          style={{
            position: 'absolute',
            top: 235,
            left: '50%',
            width: 740,
            height: 465,
            transform: `translateX(-50%) translateY(${easeRange(frame, 0, 18, 56, 0, 'freio_longo')}px) scale(${easeRange(frame, 0, SUB_TAKE_FRAMES, 0.97, 1.06, 'linear')})`,
            zIndex: 15,
            filter: `drop-shadow(0 18px 28px rgba(0,0,0,0.72)) drop-shadow(5px 5px 0px ${accentColor})`,
          }}
        >
          <Img
            src={staticFile(beat.cutoutFile)}
            style={{
              width: '100%',
              height: '100%',
              objectFit: 'contain',
            }}
          />
        </div>
      )}

      {!showCutoutNow &&
        !beat.drawing &&
        beat.visualStyle !== 'ken_burns' &&
        renderFluidPhotoShowcase(false)}

      {beat.drawing && (
        <div
          style={{
            position: 'absolute',
            top: 245,
            left: '50%',
            transform: `translateX(-50%) translateY(${slideY}px)`,
            zIndex: 16,
            filter: 'drop-shadow(0 16px 32px rgba(0,0,0,0.65))',
          }}
        >
          <ArchitecturalDrawing
            spec={{
              ...beat.drawing,
              accentColor: beat.drawing.accentColor ?? accentColor,
            }}
          />
        </div>
      )}

      {/* Titulo / Estatistica / Comparacao */}
      <div
        style={{
          position: 'absolute',
          top: hasVisualBox ? 725 : 320,
          left: 60,
          right: 60,
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          gap: 12,
          transform: `translateY(${slideY}px) scale(${cardPop})`,
          zIndex: 24,
        }}
      >
        {beat.visualStyle === 'quote_fact' && beat.highlightStat ? (
          <div style={{display: 'flex', alignItems: 'center', gap: 20}}>
            <div
              style={{
                fontFamily: 'Impact, Arial Black, sans-serif',
                fontSize: hasVisualBox ? 92 : 136,
                lineHeight: 0.95,
                color: '#FFFFFF',
                textShadow: `8px 8px 0px ${accentColor}`,
              }}
            >
              {beat.highlightStat}
            </div>
            <div
              style={{
                backgroundColor: '#111111',
                border: '2px solid #FFFFFF',
                padding: '12px 24px',
                fontFamily: 'system-ui, sans-serif',
                fontWeight: 900,
                fontSize: 30,
                color: '#FFFFFF',
                textAlign: 'center',
                textTransform: 'uppercase',
                boxShadow: `6px 6px 0px ${accentColor}`,
              }}
            >
              {beat.headline}
            </div>
          </div>
        ) : beat.visualStyle === 'split_compare' ? (
          <div style={{width: '100%', display: 'flex', flexDirection: 'column', gap: 12}}>
            <div
              style={{
                alignSelf: 'center',
                backgroundColor: '#FFFFFF',
                color: '#111111',
                padding: '8px 22px',
                fontFamily: 'Impact, Arial Black, sans-serif',
                fontSize: 34,
                transform: 'rotate(-1deg)',
                boxShadow: `6px 6px 0px ${accentColor}`,
                textTransform: 'uppercase',
                textAlign: 'center',
              }}
            >
              {beat.headline}
            </div>
            <div style={{display: 'flex', gap: 16}}>
              <div
                style={{
                  flex: 1,
                  backgroundColor: 'rgba(17,17,17,0.92)',
                  border: '2px solid rgba(255,255,255,0.7)',
                  padding: '14px 14px',
                  color: '#FFFFFF',
                  fontFamily: 'system-ui, sans-serif',
                  fontWeight: 800,
                  fontSize: 23,
                  textAlign: 'center',
                }}
              >
                {beat.compareLeft ?? 'ANTES'}
              </div>
              <div
                style={{
                  flex: 1,
                  backgroundColor: 'rgba(17,17,17,0.92)',
                  border: `2px solid ${accentColor}`,
                  padding: '14px 14px',
                  color: '#FFFFFF',
                  fontFamily: 'system-ui, sans-serif',
                  fontWeight: 800,
                  fontSize: 23,
                  textAlign: 'center',
                }}
              >
                {beat.compareRight ?? 'DEPOIS'}
              </div>
            </div>
          </div>
        ) : (
          <div
            style={{
              backgroundColor:
                beat.visualStyle === 'blueprint_card' ? '#FFFFFF' : 'rgba(17,17,17,0.92)',
              color: beat.visualStyle === 'blueprint_card' ? '#111111' : '#FFFFFF',
              border:
                beat.visualStyle === 'blueprint_card'
                  ? '3px solid #111111'
                  : '2px solid #FFFFFF',
              padding: '13px 26px',
              fontFamily: 'Impact, Arial Black, sans-serif',
              fontSize: 40,
              lineHeight: 1.08,
              textAlign: 'center',
              textTransform: 'uppercase',
              transform: 'rotate(-1deg)',
              boxShadow: `8px 8px 0px ${accentColor}`,
            }}
          >
            {beat.headline}
          </div>
        )}

        {beat.sublabel && beat.visualStyle !== 'split_compare' && (
          <div
            style={{
              backgroundColor: '#111111',
              color: '#FFFFFF',
              border: '1px solid rgba(255,255,255,0.4)',
              padding: '5px 15px',
              fontFamily: 'monospace',
              fontWeight: 700,
              fontSize: 19,
              letterSpacing: 1.2,
              textTransform: 'uppercase',
              maxWidth: '88%',
              textAlign: 'center',
            }}
          >
            {beat.sublabel}
          </div>
        )}
      </div>

      {beat.attribution && !beat.drawing && (
        <div
          style={{
            position: 'absolute',
            bottom: 295,
            right: 48,
            backgroundColor: 'rgba(0,0,0,0.65)',
            color: 'rgba(255,255,255,0.75)',
            padding: '4px 10px',
            borderRadius: 4,
            fontFamily: 'system-ui, sans-serif',
            fontSize: 15,
            zIndex: 25,
          }}
        >
          {beat.attribution}
        </div>
      )}

      {enableSfx && (
        <>
          <Sequence from={0} durationInFrames={18}>
            <Audio src={staticFile('sfx/whoosh.wav')} volume={0.15} />
          </Sequence>
          <Sequence from={4} durationInFrames={12}>
            <Audio src={staticFile('sfx/pop.wav')} volume={0.14} />
          </Sequence>
          {beat.drawing && (
            <Sequence from={3} durationInFrames={16}>
              <Audio src={staticFile('sfx/pencil.wav')} volume={0.14} />
            </Sequence>
          )}
          {beat.character?.pose === 'build_hammer' && (
            <Sequence from={10} durationInFrames={12}>
              <Audio src={staticFile('sfx/hammer.wav')} volume={0.2} />
            </Sequence>
          )}
        </>
      )}
    </AbsoluteFill>
  );
};
