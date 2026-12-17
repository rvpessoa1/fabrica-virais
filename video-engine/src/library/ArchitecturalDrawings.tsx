import React from 'react';
import {useCurrentFrame, useVideoConfig} from 'remotion';
import {easeProgress} from './easing';

export type DrawingKind =
  | 'floor_plan'
  | 'dome_layers'
  | 'arch_load'
  | 'flying_buttress'
  | 'skyscraper_damper'
  | 'aqueduct_slope'
  | 'construction_blocks'
  | 'rooftop_garden'
  | 'helipad_structure'
  | 'custom_svg';

export interface CustomSvgElement {
  tag: 'path' | 'rect' | 'circle' | 'line' | 'text';
  d?: string;
  x?: number;
  y?: number;
  width?: number;
  height?: number;
  cx?: number;
  cy?: number;
  r?: number;
  x1?: number;
  y1?: number;
  x2?: number;
  y2?: number;
  text?: string;
  stroke?: string;
  fill?: string;
  strokeWidth?: number;
  dashed?: boolean;
  markerEnd?: boolean;
}

export interface DrawingSpec {
  kind: DrawingKind;
  /** Quantidade de pilares ou blocos quando aplicavel (ex: 2 pilares na planta) */
  count?: number;
  /** Rotulos curtos para exibir junto ao desenho (ex: ["2 PILARES", "VAO 12m"]) */
  labels?: string[];
  /** Cor de destaque das setas de forca / elementos chave */
  accentColor?: string;
  /** Primitivas vetoriais geradas pelo Agente Animador SVG */
  customElements?: CustomSvgElement[];
}

const StrokePath: React.FC<{
  d: string;
  length: number;
  progress: number;
  stroke?: string;
  strokeWidth?: number | string;
  fill?: string;
  dashArray?: string;
}> = ({
  d,
  length,
  progress,
  stroke = '#FFFFFF',
  strokeWidth = 5,
  fill = 'none',
  dashArray,
}) => {
  const offset = length * (1 - Math.min(1, Math.max(0, progress)));
  return (
    <path
      d={d}
      fill={fill}
      stroke={stroke}
      strokeWidth={strokeWidth}
      strokeLinecap="round"
      strokeLinejoin="round"
      strokeDasharray={dashArray ?? `${length}`}
      strokeDashoffset={dashArray ? undefined : offset}
      opacity={dashArray ? progress : 1}
    />
  );
};

export const ArchitecturalDrawing: React.FC<{spec: DrawingSpec}> = ({spec}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const accent = spec.accentColor ?? '#E53935';
  const labels = spec.labels ?? [];

  const drawMain = easeProgress(frame, 2, Math.round(fps * 0.9), 'freio_longo');
  const drawDetail = easeProgress(frame, Math.round(fps * 0.45), Math.round(fps * 1.25), 'freio_longo');
  const popLabels = easeProgress(frame, Math.round(fps * 0.8), Math.round(fps * 1.35), 'overshoot');

  const renderCalloutPill = (text: string, x: number, y: number, idx: number) => {
    const p = easeProgress(
      frame,
      Math.round(fps * (0.65 + idx * 0.15)),
      Math.round(fps * (1.1 + idx * 0.15)),
      'overshoot',
    );
    const pillWidth = Math.max(220, text.length * 14 + 40);
    return (
      <g key={`${text}-${idx}`} transform={`translate(${x}, ${y}) scale(${p})`}>
        <rect
          x={-pillWidth / 2}
          y="-22"
          width={pillWidth}
          height="44"
          rx="6"
          fill="#111111"
          stroke={accent}
          strokeWidth="3"
        />
        <text
          x="0"
          y="7"
          textAnchor="middle"
          fill="#FFFFFF"
          fontSize="21"
          fontWeight="900"
          fontFamily="monospace"
        >
          {text}
        </text>
      </g>
    );
  };

  if (spec.kind === 'floor_plan') {
    const pillars = Math.max(1, Math.min(8, spec.count ?? 2));
    const cols = pillars <= 2 ? pillars : Math.ceil(pillars / 2);
    const rows = pillars <= 2 ? 1 : 2;
    const pillarPositions: Array<{x: number; y: number}> = [];
    for (let r = 0; r < rows; r++) {
      const y = rows === 1 ? 230 : r === 0 ? 175 : 285;
      for (let c = 0; c < cols; c++) {
        if (pillarPositions.length >= pillars) break;
        const x =
          cols === 1
            ? 320
            : 185 + (c * 270) / (cols - 1);
        pillarPositions.push({x, y});
      }
    }

    return (
      <svg width="640" height="460" viewBox="0 0 640 460">
        {/* Prancha de desenho */}
        <rect
          x="30"
          y="30"
          width="580"
          height="400"
          rx="14"
          fill="rgba(15, 23, 42, 0.9)"
          stroke="rgba(255,255,255,0.28)"
          strokeWidth="2.5"
        />
        {/* Paredes externas da planta baixa com abertura de porta */}
        <StrokePath
          d="M 100 95 L 540 95 L 540 365 L 365 365 M 275 365 L 100 365 L 100 95"
          length={1560}
          progress={drawMain}
          stroke="#FFFFFF"
          strokeWidth="10"
        />
        {/* Arco da porta */}
        <StrokePath
          d="M 275 365 A 90 90 0 0 1 365 275 L 365 365"
          length={240}
          progress={drawDetail}
          stroke="#38BDF8"
          strokeWidth="3.5"
          dashArray="6 5"
        />
        {/* Cotas tecnicas */}
        <StrokePath
          d="M 100 62 L 540 62 M 100 50 L 100 74 M 540 50 L 540 74"
          length={500}
          progress={drawDetail}
          stroke="#94A3B8"
          strokeWidth="2.5"
        />
        {/* Pilares desenhados conforme especificado na fala */}
        {pillarPositions.map((pos, idx) => {
          const pScale = easeProgress(
            frame,
            Math.round(fps * (0.4 + idx * 0.14)),
            Math.round(fps * (0.85 + idx * 0.14)),
            'overshoot',
          );
          return (
            <g key={idx} transform={`translate(${pos.x}, ${pos.y}) scale(${pScale})`}>
              <rect
                x="-22"
                y="-22"
                width="44"
                height="44"
                rx="4"
                fill={accent}
                stroke="#FFFFFF"
                strokeWidth="4"
              />
              <line x1="-18" y1="-18" x2="18" y2="18" stroke="#FFFFFF" strokeWidth="2.5" />
              <line x1="18" y1="-18" x2="-18" y2="18" stroke="#FFFFFF" strokeWidth="2.5" />
            </g>
          );
        })}
        {labels[0] && renderCalloutPill(labels[0], 320, 412, 0)}
        {labels[1] && renderCalloutPill(labels[1], 320, 48, 1)}
      </svg>
    );
  }

  if (spec.kind === 'dome_layers') {
    return (
      <svg width="640" height="460" viewBox="0 0 640 460">
        <rect
          x="30"
          y="30"
          width="580"
          height="400"
          rx="14"
          fill="rgba(15, 23, 42, 0.9)"
          stroke="rgba(255,255,255,0.28)"
          strokeWidth="2.5"
        />
        {/* Tambor de base (Travertino pesado) */}
        <StrokePath
          d="M 110 385 L 110 245 L 175 245 L 175 385 Z"
          length={450}
          progress={drawMain}
          stroke="#FFFFFF"
          strokeWidth="6"
          fill="rgba(148,163,184,0.35)"
        />
        <StrokePath
          d="M 465 385 L 465 245 L 530 245 L 530 385 Z"
          length={450}
          progress={drawMain}
          stroke="#FFFFFF"
          strokeWidth="6"
          fill="rgba(148,163,184,0.35)"
        />
        {/* Cupula externa e interna com oculo no topo */}
        <StrokePath
          d="M 110 245 A 210 185 0 0 1 280 78 M 360 78 A 210 185 0 0 1 530 245"
          length={700}
          progress={drawMain}
          stroke="#FFFFFF"
          strokeWidth="7"
        />
        <StrokePath
          d="M 175 245 A 145 140 0 0 1 280 112 M 360 112 A 145 140 0 0 1 465 245"
          length={550}
          progress={drawDetail}
          stroke="#FACC15"
          strokeWidth="5"
        />
        {/* Luz entrando pelo Oculo */}
        <polygon
          points="282,82 358,82 410,385 230,385"
          fill="rgba(250, 204, 21, 0.18)"
          opacity={popLabels}
        />
        {/* Setas de carga descendo pelas paredes */}
        <StrokePath
          d="M 210 140 Q 150 190 142 325"
          length={240}
          progress={drawDetail}
          stroke={accent}
          strokeWidth="6"
        />
        <StrokePath
          d="M 430 140 Q 490 190 498 325"
          length={240}
          progress={drawDetail}
          stroke={accent}
          strokeWidth="6"
        />
        {labels[0] && renderCalloutPill(labels[0], 320, 56, 0)}
        {labels[1] && renderCalloutPill(labels[1], 320, 405, 1)}
      </svg>
    );
  }

  if (spec.kind === 'flying_buttress' || spec.kind === 'arch_load') {
    const isButtress = spec.kind === 'flying_buttress';
    return (
      <svg width="640" height="460" viewBox="0 0 640 460">
        <rect
          x="30"
          y="30"
          width="580"
          height="400"
          rx="14"
          fill="rgba(15, 23, 42, 0.9)"
          stroke="rgba(255,255,255,0.28)"
          strokeWidth="2.5"
        />
        {/* Arco ou Nave Central */}
        <StrokePath
          d="M 210 380 L 210 195 A 110 110 0 0 1 430 195 L 430 380"
          length={760}
          progress={drawMain}
          stroke="#FFFFFF"
          strokeWidth="8"
        />
        {/* Pedra chave no topo */}
        <polygon
          points="302,74 338,74 330,104 310,104"
          fill={accent}
          stroke="#FFFFFF"
          strokeWidth="3"
          opacity={popLabels}
        />
        {isButtress && (
          <>
            {/* Arcobotantes externos */}
            <StrokePath
              d="M 105 380 L 105 190 L 145 190 L 145 380"
              length={440}
              progress={drawDetail}
              stroke="#38BDF8"
              strokeWidth="6"
            />
            <StrokePath
              d="M 495 380 L 495 190 L 535 190 L 535 380"
              length={440}
              progress={drawDetail}
              stroke="#38BDF8"
              strokeWidth="6"
            />
            <StrokePath
              d="M 145 210 Q 175 170 210 165 M 495 210 Q 465 170 430 165"
              length={220}
              progress={drawDetail}
              stroke="#FACC15"
              strokeWidth="8"
            />
          </>
        )}
        {/* Setas de distribuicao de peso */}
        <StrokePath
          d="M 320 110 Q 230 120 210 265 M 320 110 Q 410 120 430 265"
          length={420}
          progress={drawDetail}
          stroke={accent}
          strokeWidth="6"
        />
        {labels[0] && renderCalloutPill(labels[0], 320, 405, 0)}
        {labels[1] && renderCalloutPill(labels[1], 320, 52, 1)}
      </svg>
    );
  }

  if (spec.kind === 'skyscraper_damper') {
    const sway = Math.sin(frame * 0.14) * 12;
    const pendulum = -Math.sin(frame * 0.14) * 26;
    return (
      <svg width="640" height="460" viewBox="0 0 640 460">
        <rect
          x="30"
          y="30"
          width="580"
          height="400"
          rx="14"
          fill="rgba(15, 23, 42, 0.9)"
          stroke="rgba(255,255,255,0.28)"
          strokeWidth="2.5"
        />
        {/* Setas de vento */}
        <StrokePath
          d="M 75 150 L 185 150 M 75 215 L 175 215 M 75 280 L 165 280"
          length={320}
          progress={drawMain}
          stroke="#38BDF8"
          strokeWidth="5"
        />
        {/* Estrutura do arranha-ceu balancando */}
        <polygon
          points={`260,390 380,390 ${362 + sway},70 ${278 + sway},70`}
          fill="rgba(255,255,255,0.08)"
          stroke="#FFFFFF"
          strokeWidth="6"
          opacity={drawMain}
        />
        {/* Amortecedor de massa sintonizada (esfera pendurada) */}
        <line
          x1={320 + sway}
          y1="82"
          x2={320 + sway + pendulum}
          y2="168"
          stroke="#FACC15"
          strokeWidth="5"
        />
        <circle
          cx={320 + sway + pendulum}
          cy="176"
          r="26"
          fill={accent}
          stroke="#FFFFFF"
          strokeWidth="4"
        />
        {labels[0] && renderCalloutPill(labels[0], 320, 405, 0)}
      </svg>
    );
  }

  if (spec.kind === 'aqueduct_slope') {
    const waterOffset = -(frame * 4) % 40;
    return (
      <svg width="640" height="460" viewBox="0 0 640 460">
        <rect
          x="30"
          y="30"
          width="580"
          height="400"
          rx="14"
          fill="rgba(15, 23, 42, 0.9)"
          stroke="rgba(255,255,255,0.28)"
          strokeWidth="2.5"
        />
        {/* Canal inclinado */}
        <StrokePath
          d="M 75 130 L 565 162"
          length={500}
          progress={drawMain}
          stroke="#FFFFFF"
          strokeWidth="12"
        />
        {/* Fluxo de agua */}
        <line
          x1="80"
          y1="122"
          x2="560"
          y2="154"
          stroke="#38BDF8"
          strokeWidth="8"
          strokeDasharray="24 16"
          strokeDashoffset={waterOffset}
          opacity={drawDetail}
        />
        {/* Arcos do aqueduto */}
        {[120, 220, 320, 420].map((x, idx) => (
          <StrokePath
            key={x}
            d={`M ${x} 380 L ${x} 210 A 40 40 0 0 1 ${x + 80} 210 L ${x + 80} 380`}
            length={470}
            progress={easeProgress(frame, 4 + idx * 4, 24 + idx * 4, 'freio_longo')}
            stroke="#FFFFFF"
            strokeWidth="6"
          />
        ))}
        {labels[0] && renderCalloutPill(labels[0], 320, 405, 0)}
      </svg>
    );
  }

  if (spec.kind === 'rooftop_garden') {
    return (
      <svg width="640" height="460" viewBox="0 0 640 460">
        <rect
          x="30"
          y="30"
          width="580"
          height="400"
          rx="14"
          fill="rgba(15, 23, 42, 0.9)"
          stroke="rgba(255,255,255,0.28)"
          strokeWidth="2.5"
        />
        {/* Fachada Art Deco em degraus */}
        <StrokePath
          d="M 150 370 L 150 185 L 185 185 L 185 155 L 455 155 L 455 185 L 490 185 L 490 370 Z"
          length={1350}
          progress={drawMain}
          stroke="#FFFFFF"
          strokeWidth="6"
          fill="rgba(255,255,255,0.06)"
        />
        {/* Janelas verticais simetricas */}
        {[205, 255, 305, 355, 405].map((wx, idx) => (
          <StrokePath
            key={wx}
            d={`M ${wx} 195 L ${wx + 26} 195 L ${wx + 26} 345 L ${wx} 345 Z`}
            length={360}
            progress={easeProgress(frame, 6 + idx * 3, 24 + idx * 3, 'freio_longo')}
            stroke="#94A3B8"
            strokeWidth="3"
          />
        ))}
        {/* Camada impermeavel e jardim verde brotando no terraco */}
        <line
          x1="182"
          y1="150"
          x2="458"
          y2="150"
          stroke="#22C55E"
          strokeWidth="9"
          opacity={drawDetail}
        />
        {[220, 285, 355, 420].map((tx, idx) => {
          const p = easeProgress(frame, 14 + idx * 4, 28 + idx * 4, 'overshoot');
          return (
            <g key={tx} transform={`translate(${tx}, 146) scale(${p})`}>
              <line x1="0" y1="0" x2="0" y2="-24" stroke="#A16207" strokeWidth="6" />
              <circle cx="0" cy="-38" r="22" fill="#22C55E" stroke="#FFFFFF" strokeWidth="3" />
              <circle cx="-13" cy="-28" r="14" fill="#16A34A" stroke="#FFFFFF" strokeWidth="2.5" />
              <circle cx="13" cy="-28" r="14" fill="#16A34A" stroke="#FFFFFF" strokeWidth="2.5" />
            </g>
          );
        })}
        {labels[0] && renderCalloutPill(labels[0], 320, 405, 0)}
      </svg>
    );
  }

  if (spec.kind === 'helipad_structure') {
    return (
      <svg width="640" height="460" viewBox="0 0 640 460">
        <rect
          x="30"
          y="30"
          width="580"
          height="400"
          rx="14"
          fill="rgba(15, 23, 42, 0.9)"
          stroke="rgba(255,255,255,0.28)"
          strokeWidth="2.5"
        />
        {/* Laje reforçada de cobertura + pilares estruturais */}
        <StrokePath
          d="M 115 225 L 525 225 L 525 252 L 115 252 Z"
          length={900}
          progress={drawMain}
          stroke="#FFFFFF"
          strokeWidth="6"
          fill="rgba(255,255,255,0.12)"
        />
        {[155, 265, 375, 485].map((px, idx) => (
          <g key={px}>
            <StrokePath
              d={`M ${px - 16} 252 L ${px - 16} 370 M ${px + 16} 252 L ${px + 16} 370`}
              length={260}
              progress={easeProgress(frame, 8 + idx * 3, 25 + idx * 3, 'freio_longo')}
              stroke="#FFFFFF"
              strokeWidth="5"
            />
            <StrokePath
              d={`M ${px} 230 L ${px} 355`}
              length={130}
              progress={drawDetail}
              stroke={accent}
              strokeWidth="5"
            />
          </g>
        ))}
        {/* Heliponto em perspectiva no topo */}
        <g transform={`translate(320, 138) scale(${popLabels})`}>
          <ellipse
            cx="0"
            cy="0"
            rx="115"
            ry="52"
            fill="rgba(250, 204, 21, 0.14)"
            stroke="#FACC15"
            strokeWidth="6"
          />
          <text
            x="0"
            y="18"
            textAnchor="middle"
            fill="#FFFFFF"
            fontSize="54"
            fontWeight="900"
            fontFamily="Impact, Arial Black, sans-serif"
          >
            H
          </text>
        </g>
        {labels[0] && renderCalloutPill(labels[0], 320, 405, 0)}
      </svg>
    );
  }

  if (spec.kind === 'custom_svg' && spec.customElements?.length) {
    const arrowId = 'blueprint-arrow-accent';
    const goldArrowId = 'blueprint-arrow-gold';
    const whiteArrowId = 'blueprint-arrow-white';
    const resolveMarker = (stroke: string, markerEnd?: boolean) => {
      if (!markerEnd) return undefined;
      const low = stroke.toLowerCase();
      if (low === '#facc15') return `url(#${goldArrowId})`;
      if (low === '#e53935' || low === accent.toLowerCase()) return `url(#${arrowId})`;
      return `url(#${whiteArrowId})`;
    };

    return (
      <svg width="640" height="460" viewBox="0 0 640 460">
        <defs>
          <pattern id="bp-grid" width="32" height="32" patternUnits="userSpaceOnUse">
            <path
              d="M 32 0 L 0 0 0 32"
              fill="none"
              stroke="rgba(148,163,184,0.12)"
              strokeWidth="1"
            />
          </pattern>
          {[
            {id: arrowId, color: accent},
            {id: goldArrowId, color: '#FACC15'},
            {id: whiteArrowId, color: '#FFFFFF'},
          ].map((m) => (
            <marker
              key={m.id}
              id={m.id}
              viewBox="0 0 10 10"
              refX="8"
              refY="5"
              markerWidth="5.5"
              markerHeight="5.5"
              orient="auto-start-reverse"
            >
              <path d="M 0 1.5 L 9 5 L 0 8.5 z" fill={m.color} />
            </marker>
          ))}
        </defs>
        <rect
          x="30"
          y="30"
          width="580"
          height="400"
          rx="14"
          fill="rgba(15, 23, 42, 0.94)"
          stroke="rgba(255,255,255,0.3)"
          strokeWidth="2.5"
        />
        <rect x="34" y="34" width="572" height="392" rx="12" fill="url(#bp-grid)" />
        {spec.customElements.map((el, idx) => {
          const p = easeProgress(
            frame,
            2 + idx * 3,
            Math.round(fps * 0.65) + idx * 3,
            'freio_longo',
          );
          const stroke = el.stroke ?? '#FFFFFF';
          const fill = el.fill ?? 'none';
          const sw = el.strokeWidth ?? 5;
          const marker = resolveMarker(stroke, el.markerEnd);
          const dash = el.dashed ? '8 6' : undefined;

          if (el.tag === 'path' && el.d) {
            return (
              <path
                key={idx}
                d={el.d}
                pathLength={1}
                fill={fill}
                stroke={stroke}
                strokeWidth={sw}
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeDasharray={dash ?? '1'}
                strokeDashoffset={dash ? undefined : 1 - p}
                opacity={p}
                markerEnd={marker}
              />
            );
          }
          if (el.tag === 'rect') {
            return (
              <rect
                key={idx}
                x={el.x ?? 100}
                y={el.y ?? 100}
                width={(el.width ?? 80) * p}
                height={el.height ?? 60}
                rx="4"
                stroke={stroke}
                fill={fill}
                strokeWidth={sw}
                strokeDasharray={dash}
                opacity={p}
              />
            );
          }
          if (el.tag === 'circle') {
            return (
              <circle
                key={idx}
                cx={el.cx ?? 320}
                cy={el.cy ?? 230}
                r={(el.r ?? 40) * p}
                stroke={stroke}
                fill={fill}
                strokeWidth={sw}
                strokeDasharray={dash}
                opacity={p}
              />
            );
          }
          if (el.tag === 'text' && el.text) {
            return (
              <g key={idx} transform={`translate(${el.x ?? 320}, ${el.y ?? 120}) scale(${p})`}>
                <rect
                  x={-(el.text.length * 6 + 12)}
                  y="-15"
                  width={el.text.length * 12 + 24}
                  height="26"
                  rx="4"
                  fill="rgba(15, 23, 42, 0.9)"
                  stroke={stroke}
                  strokeWidth="1.5"
                />
                <text
                  x="0"
                  y="3"
                  textAnchor="middle"
                  fill={stroke}
                  fontSize="16"
                  fontWeight="800"
                  fontFamily="monospace"
                >
                  {el.text}
                </text>
              </g>
            );
          }
          return (
            <line
              key={idx}
              x1={el.x1 ?? 100}
              y1={el.y1 ?? 230}
              x2={(el.x1 ?? 100) + ((el.x2 ?? 500) - (el.x1 ?? 100)) * p}
              y2={(el.y1 ?? 230) + ((el.y2 ?? 230) - (el.y1 ?? 230)) * p}
              stroke={stroke}
              strokeWidth={sw}
              strokeDasharray={dash}
              strokeLinecap="round"
              markerEnd={marker}
            />
          );
        })}
        {labels[0] && renderCalloutPill(labels[0], 320, 405, 0)}
      </svg>
    );
  }

  // Default: construction_blocks (blocos de alvenaria subindo passo a passo)
  const blockCount = Math.max(2, Math.min(8, spec.count ?? 4));
  return (
    <svg width="640" height="460" viewBox="0 0 640 460">
      <rect
        x="30"
        y="30"
        width="580"
        height="400"
        rx="14"
        fill="rgba(15, 23, 42, 0.9)"
        stroke="rgba(255,255,255,0.28)"
        strokeWidth="2.5"
      />
      <line x1="90" y1="365" x2="550" y2="365" stroke="#FFFFFF" strokeWidth="5" />
      {Array.from({length: blockCount}).map((_, idx) => {
        const startF = Math.round(idx * (fps * 0.18));
        const p = easeProgress(frame, startF, startF + 14, 'overshoot');
        const col = idx % 2;
        const row = Math.floor(idx / 2);
        const bx = 190 + col * 135;
        const by = 305 - row * 58;
        return (
          <g key={idx} transform={`translate(${bx}, ${by - (1 - p) * 70}) scale(${p})`}>
            <rect
              x="0"
              y="0"
              width="125"
              height="52"
              rx="6"
              fill={idx === blockCount - 1 ? accent : '#334155'}
              stroke="#FFFFFF"
              strokeWidth="4"
            />
          </g>
        );
      })}
      {labels[0] && renderCalloutPill(labels[0], 320, 405, 0)}
    </svg>
  );
};
