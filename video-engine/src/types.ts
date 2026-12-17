import {
  CharacterExpression,
  CharacterPose,
  CharacterRole,
} from './library/StickCharacter';
import {DrawingSpec} from './library/ArchitecturalDrawings';
import {StageEnvironment} from './library/SceneStages';

export type VisualStyle =
  | 'animated_blueprint'
  | 'stick_scene'
  | 'blueprint_card'
  | 'ken_burns'
  | 'quote_fact'
  | 'split_compare';

export type CameraMotion =
  | 'static'
  | 'push_in'
  | 'pan_left'
  | 'pan_right'
  | 'crash_zoom';

export interface CharacterCue {
  role: CharacterRole;
  expression: CharacterExpression;
  pose: CharacterPose;
  position?: 'left' | 'right' | 'center';
}

export interface CaptionWord {
  text: string;
  startMs: number;
  endMs: number;
}

export interface TimelineBeat {
  id: string;
  sectionLabel: string;
  visualStyle: VisualStyle;
  stage?: StageEnvironment;
  cameraMotion?: CameraMotion;
  headline: string;
  sublabel?: string;
  highlightStat?: string;
  compareLeft?: string;
  compareRight?: string;
  imageFile?: string;
  cutoutFile?: string;
  galleryFiles?: string[];
  attribution?: string;
  character?: CharacterCue;
  companionCharacter?: CharacterCue;
  drawing?: DrawingSpec;
  startMs: number;
  endMs: number;
}

export type ArchitectureReelProps = {
  channelName: string;
  topicTitle: string;
  accentColor: string;
  audioFile?: string;
  musicFile?: string;
  totalDurationMs: number;
  beats: TimelineBeat[];
  captions: CaptionWord[];
  mouthLevels?: number[];
  ctaText: string;
};
