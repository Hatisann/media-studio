export type MethodCategory = 'base' | 'application';

export type LectureMethod = {
  id: string;
  title: string;
  recognition: string;
  procedure: string[];
  caution: string[];
  example_ids: string[];
};

export type LectureSection = {
  type: MethodCategory | 'summary';
  title: string;
  methods: LectureMethod[];
};

export type LectureExample = {
  id: string;
  title: string;
  problem: string[];
  method_ids: string[];
  steps: string[];
  answer: string;
  source_pages: number[];
  problem_source: {
    type: 'past_paper' | 'similar';
    source_label?: string;
    creation_basis?: string;
  };
};

export type FlowNode = {
  id: string;
  question: string;
  yes: string;
  no: string;
  method_id?: string;
};

export type BackgroundMusicSettings = {
  file: string;
  volume: number;
  loop_duration_seconds?: number;
  fade_in_seconds?: number;
  fade_out_seconds?: number;
  loop?: boolean;
};

export type LectureSceneKind =
  | 'title'
  | 'prerequisite'
  | 'base-explanation'
  | 'base-example'
  | 'base-summary'
  | 'application-explanation'
  | 'application-example'
  | 'application-summary'
  | 'ending'
  | 'section'
  | 'method'
  | 'flowchart'
  | 'example'
  | 'diagram'
  | 'summary';

export type LectureScene = {
  kind: LectureSceneKind;
  title: string;
  body: string[];
  narration?: string;
  reading_text?: string;
  duration_seconds?: number;
  voicevox?: {
    audio_file: string;
    duration_seconds: number;
    speaker_id: number;
    speed_scale: number;
    pause_before_seconds?: number;
  };
  method_id?: string;
  example_id?: string;
  layout?: 'textbook' | 'graph' | 'split' | 'focus';
  subtitle?: string[];
  manim?: {
    file?: string;
    scene_name?: string;
    kind: 'axes' | 'graph' | 'mapping' | 'proof' | 'formula' | 'table';
    equations?: string[];
    curves?: Array<{
      label: string;
      points: Array<{x: number; y: number}>;
      label_position?: {x: number; y: number};
    }>;
    x_range?: [number, number];
    y_range?: [number, number];
    points?: Array<{x: number; y: number; label: string}>;
    vectors?: Array<{x: number; y: number; label?: string}>;
    arrows?: Array<{from: string; to: string; label?: string}>;
  };
  diagram?: {
    kind: 'graph' | 'coordinate' | 'arrow' | 'mapping' | 'table' | 'formula';
    title?: string;
    equations?: string[];
    points?: Array<{x: number; y: number; label: string}>;
    arrows?: Array<{from: string; to: string; label?: string}>;
    rows?: string[][];
  };
};

export type LectureData = {
  status: 'ready_for_agent' | 'structured';
  title: string;
  unit: string;
  summary: string;
  target_level: string;
  prerequisites: Array<{
    id: string;
    title: string;
    description: string;
    overview_video_url?: string;
  }>;
  normalization_notes: Array<{
    source_name: string;
    general_name: string;
    reason: string;
    source_pages: number[];
    confidence?: 'certain' | 'conditional' | 'needs_review';
  }>;
  sections: LectureSection[];
  examples: LectureExample[];
  flowchart: FlowNode[];
  remotion: {
    width: 1920;
    height: 1080;
    fps: 30;
    duration_seconds?: number;
    bgm?: BackgroundMusicSettings;
    scenes: LectureScene[];
  };
};
