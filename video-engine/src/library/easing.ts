import {Easing, interpolate} from 'remotion';

export type CurvePreset =
  | 'freio_longo'
  | 'pico'
  | 'pico_suave'
  | 'arranque_tardio'
  | 'geo_all_day'
  | 'overshoot'
  | 'elastico'
  | 'linear';

const CURVE_MAP: Record<CurvePreset, (t: number) => number> = {
  // Explosao inicial + desaceleracao longa e sedosa (estilo Editor de Curvas)
  freio_longo: Easing.bezier(0.08, 0.92, 0.18, 1.0),
  pico: Easing.bezier(0.12, 0.96, 0.24, 1.0),
  pico_suave: Easing.bezier(0.22, 0.85, 0.35, 1.0),
  arranque_tardio: Easing.bezier(0.75, 0.0, 0.9, 0.5),
  geo_all_day: Easing.bezier(0.42, 0.0, 0.2, 1.0),
  overshoot: Easing.out(Easing.back(1.55)),
  elastico: Easing.out(Easing.elastic(1.05)),
  linear: Easing.linear,
};

export function easeProgress(
  frame: number,
  startFrame: number,
  endFrame: number,
  preset: CurvePreset = 'freio_longo',
): number {
  const safeEnd = Math.max(startFrame + 1, endFrame);
  return interpolate(frame, [startFrame, safeEnd], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: CURVE_MAP[preset] ?? CURVE_MAP.freio_longo,
  });
}

export function easeRange(
  frame: number,
  startFrame: number,
  endFrame: number,
  fromValue: number,
  toValue: number,
  preset: CurvePreset = 'freio_longo',
): number {
  const p = easeProgress(frame, startFrame, endFrame, preset);
  return fromValue + (toValue - fromValue) * p;
}
