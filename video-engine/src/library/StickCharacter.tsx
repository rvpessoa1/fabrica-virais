import React from 'react';
import {useCurrentFrame} from 'remotion';
import {easeProgress} from './easing';

export type CharacterRole = 'arquiteto' | 'engenheiro' | 'construtor' | 'chefe';

export type CharacterExpression =
  | 'neutral'
  | 'happy_open'
  | 'happy_closed'
  | 'happy_ecstatic'
  | 'shocked'
  | 'angry_shout'
  | 'angry_wince'
  | 'nervous_sweat'
  | 'focused'
  | 'cool_shades'
  | 'thinking'
  | 'blink'
  | 'worried';

export type CharacterPose =
  | 'idle'
  | 'walk'
  | 'point_board'
  | 'build_hammer'
  | 'lift_pillar'
  | 'shocked_jump'
  | 'thinking'
  | 'celebrate'
  | 'sip_coffee';

export interface StickCharacterProps {
  role?: CharacterRole;
  expression?: CharacterExpression;
  pose?: CharacterPose;
  scale?: number;
  flipX?: boolean;
  popFrame?: number;
  mouthOpen?: number;
}

const OUTFIT_COLORS: Record<
  CharacterRole,
  {shirt: string; detail: string; hat: string | null; hair: string}
> = {
  construtor: {
    shirt: '#F97316',
    detail: '#FACC15',
    hat: '#FACC15',
    hair: '#334155',
  },
  arquiteto: {
    shirt: '#F8FAFC',
    detail: '#E53935',
    hat: '#FACC15',
    hair: '#1E293B',
  },
  engenheiro: {
    shirt: '#38BDF8',
    detail: '#1E293B',
    hat: null,
    hair: '#1E2430',
  },
  chefe: {
    shirt: '#1E293B',
    detail: '#E53935',
    hat: null,
    hair: '#64748B',
  },
};

function renderFace(
  expression: CharacterExpression,
  frame: number,
  mouthOpen = 0,
) {
  const autoBlink =
    frame % 88 >= 84 &&
    expression !== 'shocked' &&
    expression !== 'cool_shades';
  const activeExpr = autoBlink ? 'blink' : expression;
  const lookX = Math.sin(frame * 0.045) * 2.2;
  const browLift = mouthOpen * -2.6;

  const speaking =
    mouthOpen > 0.06 &&
    activeExpr !== 'shocked' &&
    activeExpr !== 'angry_shout';

  const speakMouth = speaking ? (
    <g>
      <ellipse
        cx="0"
        cy="14"
        rx={6.5 + mouthOpen * 6.5}
        ry={2.8 + mouthOpen * 9}
        fill="#7F1D1D"
        stroke="#111111"
        strokeWidth="3.2"
      />
      {mouthOpen > 0.32 && (
        <path
          d={`M ${-4 - mouthOpen * 3} 9 L ${4 + mouthOpen * 3} 9`}
          stroke="#FFFFFF"
          strokeWidth="2.8"
          strokeLinecap="round"
        />
      )}
    </g>
  ) : null;

  switch (activeExpr) {
    case 'blink':
      return (
        <g stroke="#111111" strokeWidth="3.8" strokeLinecap="round" fill="none">
          <path d="M -22 -6 Q -15 -2 -8 -6" />
          <path d="M 8 -6 Q 15 -2 22 -6" />
          {speakMouth ?? <path d="M -8 14 Q 0 18 8 14" />}
        </g>
      );
    case 'happy_open':
    case 'happy_ecstatic':
      return (
        <g>
          {activeExpr === 'happy_ecstatic' ? (
            <g stroke="#111111" strokeWidth="4" strokeLinecap="round" fill="none">
              <path d="M -22 -6 Q -15 -14 -8 -6" />
              <path d="M 8 -6 Q 15 -14 22 -6" />
            </g>
          ) : (
            <g fill="#111111">
              <circle cx={-15 + lookX} cy="-7" r="4.6" />
              <circle cx={15 + lookX} cy="-7" r="4.6" />
            </g>
          )}
          {speakMouth ?? (
            <path
              d="M -14 10 Q 0 27 14 10 Z"
              fill="#E53935"
              stroke="#111111"
              strokeWidth="3.5"
              strokeLinejoin="round"
            />
          )}
        </g>
      );
    case 'happy_closed':
      return (
        <g stroke="#111111" strokeWidth="4" strokeLinecap="round" fill="none">
          <path d="M -22 -6 Q -15 -13 -8 -6" />
          <path d="M 8 -6 Q 15 -13 22 -6" />
          {speakMouth ?? <path d="M -12 11 Q 0 22 12 11" />}
        </g>
      );
    case 'shocked':
      return (
        <g>
          <circle cx="-16" cy="-8" r="8" fill="#FFFFFF" stroke="#111111" strokeWidth="3.2" />
          <circle cx="16" cy="-8" r="8" fill="#FFFFFF" stroke="#111111" strokeWidth="3.2" />
          <circle cx={-16 + lookX * 0.6} cy="-8" r="3.2" fill="#111111" />
          <circle cx={16 + lookX * 0.6} cy="-8" r="3.2" fill="#111111" />
          <ellipse cx="0" cy="17" rx="9" ry={10 + mouthOpen * 4} fill="#111111" />
        </g>
      );
    case 'focused':
    case 'thinking':
      return (
        <g>
          <path
            d={`M -23 ${-14 + browLift} L -8 ${-11 + browLift}`}
            stroke="#111111"
            strokeWidth="3.6"
            strokeLinecap="round"
          />
          <path
            d={`M 8 ${-14 + browLift} L 22 ${-15 + browLift}`}
            stroke="#111111"
            strokeWidth="3.6"
            strokeLinecap="round"
          />
          <circle cx={-15 + lookX} cy="-4" r="4.4" fill="#111111" />
          <circle cx={15 + lookX} cy="-4" r="4.4" fill="#111111" />
          {speakMouth ?? (
            <path
              d="M -9 13 Q 1 17 10 12"
              stroke="#111111"
              strokeWidth="3.6"
              strokeLinecap="round"
              fill="none"
            />
          )}
        </g>
      );
    case 'cool_shades':
      return (
        <g>
          <rect x="-29" y="-15" width="25" height="15" rx="4" fill="#111111" />
          <rect x="4" y="-15" width="25" height="15" rx="4" fill="#111111" />
          <line x1="-4" y1="-9" x2="4" y2="-9" stroke="#111111" strokeWidth="4" />
          <line x1="-24" y1="-11" x2="-16" y2="-5" stroke="#FFFFFF" strokeWidth="2" opacity="0.7" />
          {speakMouth ?? (
            <path
              d="M -10 13 Q 3 19 14 10"
              stroke="#111111"
              strokeWidth="3.8"
              strokeLinecap="round"
              fill="none"
            />
          )}
        </g>
      );
    default:
      return (
        <g>
          <path
            d={`M -22 ${-15 + browLift} Q -15 ${-18 + browLift} -8 ${-15 + browLift}`}
            stroke="#111111"
            strokeWidth="3.2"
            strokeLinecap="round"
            fill="none"
          />
          <path
            d={`M 8 ${-15 + browLift} Q 15 ${-18 + browLift} 22 ${-15 + browLift}`}
            stroke="#111111"
            strokeWidth="3.2"
            strokeLinecap="round"
            fill="none"
          />
          <circle cx={-15 + lookX} cy="-6" r="4.6" fill="#111111" />
          <circle cx={15 + lookX} cy="-6" r="4.6" fill="#111111" />
          {speakMouth ?? (
            <path
              d="M -10 12 Q 0 20 10 12"
              stroke="#111111"
              strokeWidth="3.8"
              strokeLinecap="round"
              fill="none"
            />
          )}
        </g>
      );
  }
}

export const StickCharacter: React.FC<StickCharacterProps> = ({
  role = 'construtor',
  expression = 'neutral',
  pose = 'point_board',
  scale = 1,
  flipX = false,
  popFrame = 0,
  mouthOpen = 0,
}) => {
  const frame = useCurrentFrame();
  const colors = OUTFIT_COLORS[role];

  const localPop = Math.max(0, frame - popFrame);
  const popP = easeProgress(localPop, 0, 9, 'overshoot');
  const headScaleX = localPop < 9 ? 1.12 - 0.12 * popP : 1;
  const headScaleY = localPop < 9 ? 0.9 + 0.1 * popP : 1;

  // Movimento organico fluido: respiracao, balanco suave do tronco e enfase da fala
  const t = frame * 0.14;
  const breath = Math.sin(t * 0.85);
  const swayDeg = Math.sin(t * 0.55) * 1.8;
  const headTiltDeg = Math.sin(t * 0.7 + 0.8) * 2.8 + mouthOpen * 3.2;
  const gestureWave = Math.sin(t * 1.25) * 9 + mouthOpen * 11;
  const secondaryWave = Math.cos(t * 0.95) * 6;

  const bob =
    pose === 'walk'
      ? Math.abs(Math.sin(t * 1.8)) * -9
      : pose === 'celebrate' || pose === 'shocked_jump'
        ? Math.abs(Math.sin(t * 2.0)) * -13
        : breath * 3.2 - mouthOpen * 2.5;

  const walkSwing = pose === 'walk' ? Math.sin(t * 1.8) * 22 : 0;
  const hammerAngle = pose === 'build_hammer' ? Math.sin(t * 2.3) * 34 - 10 : 0;

  const leftLegPath =
    pose === 'walk'
      ? `M -14 148 Q ${-20 + walkSwing * 0.6} 185 ${-18 + walkSwing} 224`
      : `M -14 148 Q ${-20 + swayDeg} 186 -16 224`;
  const rightLegPath =
    pose === 'walk'
      ? `M 14 148 Q ${20 - walkSwing * 0.6} 185 ${18 - walkSwing} 224`
      : `M 14 148 Q ${20 + swayDeg} 186 16 224`;

  const leftFootX = pose === 'walk' ? -18 + walkSwing : -16;
  const rightFootX = pose === 'walk' ? 18 - walkSwing : 16;

  // Gestos continuos e vivos dos bracos e maos durante toda a fala
  let leftHand = {x: -38 + secondaryWave * 0.5, y: 136 + breath * 3};
  let rightHand = {x: 42 + gestureWave * 0.6, y: 122 - mouthOpen * 12};
  let leftCtrl = {x: -48, y: 104};
  let rightCtrl = {x: 52, y: 98};

  if (pose === 'point_board') {
    leftHand = {x: -34 + secondaryWave * 0.6, y: 130 + breath * 3};
    leftCtrl = {x: -46, y: 100};
    rightHand = {x: 92 + gestureWave * 0.55, y: 34 - gestureWave * 0.7};
    rightCtrl = {x: 62, y: 58 - gestureWave * 0.35};
  } else if (pose === 'build_hammer') {
    leftHand = {x: -32, y: 130};
    rightHand = {
      x: 64 + Math.cos((hammerAngle * Math.PI) / 180) * 20,
      y: 56 + Math.sin((hammerAngle * Math.PI) / 180) * 34,
    };
    rightCtrl = {x: 52, y: 52};
  } else if (pose === 'lift_pillar') {
    leftHand = {x: -38, y: 10 - Math.abs(gestureWave) * 0.35};
    rightHand = {x: 38, y: 10 - Math.abs(gestureWave) * 0.35};
    leftCtrl = {x: -54, y: 40};
    rightCtrl = {x: 54, y: 40};
  } else if (pose === 'celebrate' || pose === 'shocked_jump') {
    leftHand = {x: -54 - gestureWave * 0.4, y: 4 + secondaryWave};
    rightHand = {x: 54 + gestureWave * 0.4, y: 4 - secondaryWave};
    leftCtrl = {x: -64, y: 38};
    rightCtrl = {x: 64, y: 38};
  } else if (pose === 'thinking') {
    leftHand = {x: -30, y: 130 + breath * 2};
    rightHand = {x: 20 + secondaryWave * 0.3, y: 44 + breath * 2};
    rightCtrl = {x: 54, y: 74};
  } else if (pose === 'walk') {
    leftHand = {x: -36 - walkSwing * 0.7, y: 134};
    rightHand = {x: 36 + walkSwing * 0.7, y: 134};
    leftCtrl = {x: -42 - walkSwing * 0.5, y: 102};
    rightCtrl = {x: 42 + walkSwing * 0.5, y: 102};
  }

  const leftArmPath = `M -24 68 Q ${leftCtrl.x} ${leftCtrl.y} ${leftHand.x} ${leftHand.y}`;
  const rightArmPath = `M 24 68 Q ${rightCtrl.x} ${rightCtrl.y} ${rightHand.x} ${rightHand.y}`;

  return (
    <g
      transform={`scale(${flipX ? -scale : scale}, ${scale}) translate(0, ${bob})`}
    >
      {/* Sombra de contato suave no piso */}
      <ellipse
        cx="0"
        cy={232 - bob * 0.45}
        rx={46 + breath * 2}
        ry="11"
        fill="rgba(0,0,0,0.34)"
      />

      {/* Pernas rubber-hose */}
      <g fill="none" stroke="#111111" strokeWidth="11" strokeLinecap="round">
        <path d={leftLegPath} />
        <path d={rightLegPath} />
      </g>

      {/* Botas de obra arredondadas */}
      <g fill="#7C4A2D" stroke="#111111" strokeWidth="4">
        <ellipse cx={leftFootX - 6} cy="227" rx="15" ry="8.5" />
        <ellipse cx={rightFootX + 6} cy="227" rx="15" ry="8.5" />
      </g>

      {/* Tronco com respiracao e balanco natural */}
      <g transform={`translate(0, 102) rotate(${swayDeg}) scale(${1 + breath * 0.015}, ${1 - breath * 0.01}) translate(0, -102)`}>
        <rect
          x="-29"
          y="52"
          width="58"
          height="102"
          rx="25"
          fill={colors.shirt}
          stroke="#111111"
          strokeWidth="4.5"
        />

        {role === 'construtor' && (
          <g>
            {/* Colete refletivo de obra e cracha de apresentador */}
            <rect x="-25" y="94" width="50" height="11" fill={colors.detail} stroke="#111111" strokeWidth="2.5" />
            <rect x="-19" y="54" width="11" height="40" fill={colors.detail} stroke="#111111" strokeWidth="2.2" />
            <rect x="8" y="54" width="11" height="40" fill={colors.detail} stroke="#111111" strokeWidth="2.2" />
            <rect x="-7" y="112" width="14" height="18" rx="3" fill="#FFFFFF" stroke="#111111" strokeWidth="2.2" />
          </g>
        )}
        {role === 'engenheiro' && (
          <g>
            <path d="M -12 54 L 0 88 L 12 54" fill="none" stroke="#1E293B" strokeWidth="4" />
            <rect x="-8" y="88" width="16" height="22" rx="3" fill="#FFFFFF" stroke="#111111" strokeWidth="2.5" />
          </g>
        )}
        {role === 'chefe' && (
          <path
            d="M -6 56 L 6 56 L 4 104 L 0 112 L -4 104 Z"
            fill={colors.detail}
            stroke="#111111"
            strokeWidth="2.5"
          />
        )}
        {role === 'arquiteto' && (
          <path
            d="M -8 56 L 0 74 L 8 56"
            fill="none"
            stroke={colors.detail}
            strokeWidth="4"
            strokeLinejoin="round"
          />
        )}

        {/* Bracos rubber-hose + Maos expressivas com luva/creme */}
        <g fill="none" stroke="#111111" strokeWidth="10" strokeLinecap="round">
          <path d={leftArmPath} />
          <path d={rightArmPath} />
        </g>
        <circle
          cx={leftHand.x}
          cy={leftHand.y}
          r="8.5"
          fill="#FFFDF5"
          stroke="#111111"
          strokeWidth="3.5"
        />
        <circle
          cx={rightHand.x}
          cy={rightHand.y}
          r="8.5"
          fill="#FFFDF5"
          stroke="#111111"
          strokeWidth="3.5"
        />

        {pose === 'build_hammer' && (
          <g
            transform={`translate(${rightHand.x}, ${rightHand.y}) rotate(${hammerAngle + 25})`}
          >
            <line x1="0" y1="0" x2="0" y2="-34" stroke="#92400E" strokeWidth="6" strokeLinecap="round" />
            <rect x="-15" y="-44" width="30" height="13" rx="3" fill="#94A3B8" stroke="#111111" strokeWidth="3" />
          </g>
        )}

        {/* Cabeca com inclinacao natural de fala + capacete de construtor */}
        <g
          transform={`translate(0, 0) rotate(${headTiltDeg}) scale(${headScaleX}, ${headScaleY})`}
        >
          <circle
            cx="0"
            cy="0"
            r="48"
            fill="#FFFDF5"
            stroke="#111111"
            strokeWidth="4.8"
          />
          <path
            d="M -38 26 A 45 45 0 0 0 38 26"
            fill="none"
            stroke="rgba(0,0,0,0.08)"
            strokeWidth="6"
            strokeLinecap="round"
          />

          {colors.hat ? (
            <g>
              <path
                d="M -49 -12 C -46 -56, 46 -56, 49 -12 Z"
                fill={colors.hat}
                stroke="#111111"
                strokeWidth="4.2"
                strokeLinejoin="round"
              />
              <rect
                x="-55"
                y="-15"
                width="110"
                height="10"
                rx="5"
                fill={colors.hat}
                stroke="#111111"
                strokeWidth="4"
              />
              <rect
                x="-10"
                y="-49"
                width="20"
                height="34"
                rx="6"
                fill="#FEF08A"
                stroke="#111111"
                strokeWidth="3"
              />
            </g>
          ) : (
            <path
              d="M -46 -12 C -44 -54, 44 -54, 46 -12 C 26 -28, -10 -14, -46 -12 Z"
              fill={colors.hair}
              stroke="#111111"
              strokeWidth="4"
              strokeLinejoin="round"
            />
          )}

          <g transform="translate(0, 6)">
            {renderFace(expression, frame, mouthOpen)}
          </g>
        </g>
      </g>
    </g>
  );
};
