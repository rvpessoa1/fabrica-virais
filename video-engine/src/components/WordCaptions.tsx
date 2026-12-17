import React, {useMemo} from 'react';
import {useCurrentFrame, useVideoConfig} from 'remotion';
import {CaptionWord} from '../types';

interface WordCaptionsProps {
  captions: CaptionWord[];
  accentColor: string;
}

interface CaptionPage {
  words: CaptionWord[];
  startMs: number;
  endMs: number;
}

const WORDS_PER_PAGE = 3;

export const WordCaptions: React.FC<WordCaptionsProps> = ({
  captions,
  accentColor,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const currentMs = (frame / fps) * 1000;

  const pages = useMemo<CaptionPage[]>(() => {
    const result: CaptionPage[] = [];
    for (let i = 0; i < captions.length; i += WORDS_PER_PAGE) {
      const slice = captions.slice(i, i + WORDS_PER_PAGE);
      if (slice.length === 0) continue;
      result.push({
        words: slice,
        startMs: slice[0].startMs,
        endMs: slice[slice.length - 1].endMs,
      });
    }
    return result;
  }, [captions]);

  const activePage = pages.find(
    (p, index) => {
      const nextPage = pages[index + 1];
      const upperBound = nextPage ? nextPage.startMs : p.endMs + 600;
      return currentMs >= p.startMs && currentMs < upperBound;
    },
  );

  if (!activePage) {
    return null;
  }

  return (
    <div
      style={{
        position: 'absolute',
        top: '72%',
        left: 64,
        right: 64,
        display: 'flex',
        flexWrap: 'wrap',
        justifyContent: 'center',
        alignItems: 'center',
        gap: '10px 14px',
        zIndex: 40,
      }}
    >
      {activePage.words.map((word, idx) => {
        const isActive =
          currentMs >= word.startMs && currentMs <= word.endMs + 40;
        return (
          <span
            key={`${word.startMs}-${idx}`}
            style={{
              fontFamily: 'system-ui, -apple-system, Segoe UI, sans-serif',
              fontWeight: 900,
              fontSize: 54,
              lineHeight: 1.15,
              color: '#FFFFFF',
              backgroundColor: isActive ? accentColor : 'rgba(13, 16, 23, 0.72)',
              padding: isActive ? '6px 16px' : '6px 10px',
              borderRadius: 6,
              textTransform: 'uppercase',
              letterSpacing: 0.5,
              textShadow: '0 3px 8px rgba(0,0,0,0.95)',
              transform: isActive ? 'scale(1.06)' : 'scale(1)',
              boxShadow: isActive ? '4px 4px 0px #000000' : 'none',
            }}
          >
            {word.text}
          </span>
        );
      })}
    </div>
  );
};
