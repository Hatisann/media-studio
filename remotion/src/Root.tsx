import React from 'react';
import {AbsoluteFill, Composition, Sequence, useCurrentFrame, useVideoConfig} from 'remotion';
import {COLORS, FONT_FAMILY, FPS, HEIGHT, WIDTH} from './theme';
import {EXAMPLES} from './content';
import {QuadraticVideo} from './quadratic';
import {BackgroundMusic} from './components';
import {
  calculateLectureMetadata,
  DEFAULT_LECTURE,
  LectureTemplate,
} from './lecture-template';
import differentialLectureProps from '../../textbooks/processed/微分/スキャン_20261126-2130/lecture.json';
import {
  ConceptScene,
  CONCEPT_FRAMES,
  ExampleScene,
  exampleFrames,
  SummaryScene,
  SUMMARY_FRAMES,
  TitleScene,
  TITLE_FRAMES,
} from './scenes';

type Segment = {element: React.ReactElement; frames: number};

const segments: Segment[] = [
  {element: <TitleScene />, frames: TITLE_FRAMES},
  {element: <ConceptScene />, frames: CONCEPT_FRAMES},
  ...EXAMPLES.map((example) => ({
    element: <ExampleScene example={example} />,
    frames: exampleFrames(example),
  })),
  {element: <SummaryScene />, frames: SUMMARY_FRAMES},
];

const segmentStarts: number[] = [];
let totalFrames = 0;
for (const segment of segments) {
  segmentStarts.push(totalFrames);
  totalFrames += segment.frames;
}

export const IntegerProblems: React.FC = () => {
  const frame = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();

  return (
    <AbsoluteFill style={{fontFamily: FONT_FAMILY, width: WIDTH, height: HEIGHT}}>
      {segments.map((segment, i) => (
        <Sequence key={i} from={segmentStarts[i]} durationInFrames={segment.frames}>
          {segment.element}
        </Sequence>
      ))}
      <BackgroundMusic />
      <div
        style={{
          position: 'absolute',
          top: 52,
          left: 140,
          fontSize: 28,
          color: COLORS.muted,
          fontWeight: 700,
        }}
      >
        東大数学 ｜ 整数問題
      </div>
      <div
        style={{
          position: 'absolute',
          left: 0,
          bottom: 0,
          height: 8,
          width: (frame / durationInFrames) * WIDTH,
          background: COLORS.accent,
        }}
      />
    </AbsoluteFill>
  );
};

const QuadraticMinimumWithMusic: React.FC = () => (
  <>
    <QuadraticVideo />
    <BackgroundMusic />
  </>
);

export const RemotionRoot: React.FC = () => (
  <>
    <Composition
      id="IntegerProblems"
      component={IntegerProblems}
      durationInFrames={totalFrames}
      fps={FPS}
      width={WIDTH}
      height={HEIGHT}
    />
    <Composition
      id="QuadraticMinimum"
      component={QuadraticMinimumWithMusic}
      durationInFrames={1800}
      fps={FPS}
      width={WIDTH}
      height={HEIGHT}
    />
    <Composition
      id="LectureTemplate"
      component={LectureTemplate}
      fps={FPS}
      width={WIDTH}
      height={HEIGHT}
      calculateMetadata={calculateLectureMetadata}
      defaultProps={DEFAULT_LECTURE}
    />
    <Composition
      id="DifferentialLecture"
      component={LectureTemplate}
      fps={FPS}
      width={WIDTH}
      height={HEIGHT}
      calculateMetadata={calculateLectureMetadata}
      defaultProps={differentialLectureProps as typeof DEFAULT_LECTURE}
    />
  </>
);
