import React from 'react';
import {AbsoluteFill} from 'remotion';
import {Reveal, SceneFrame} from './components';
import {CONCEPTS, EXAMPLES, Example, Point, SUMMARY} from './content';
import {COLORS, FPS} from './theme';

const sec = (seconds: number) => Math.round(seconds * FPS);

const CARD_STEP = sec(4);
const CARD_LEAD = sec(1);
const CARD_HOLD = sec(3);
const SUMMARY_HOLD = sec(1);

const STEP_FRAMES = sec(4);
const EXAMPLE_LEAD = sec(1);
const EXAMPLE_HOLD = sec(3);

export const TITLE_FRAMES = sec(6);
export const CONCEPT_FRAMES = CARD_LEAD + CONCEPTS.length * CARD_STEP + CARD_HOLD;
export const SUMMARY_FRAMES = CARD_LEAD + SUMMARY.length * CARD_STEP + SUMMARY_HOLD;
export const exampleFrames = (example: Example) =>
  EXAMPLE_LEAD + (example.steps.length + 1) * STEP_FRAMES + EXAMPLE_HOLD;

export const TitleScene: React.FC = () => (
  <SceneFrame durationInFrames={TITLE_FRAMES}>
    <AbsoluteFill
      style={{justifyContent: 'center', alignItems: 'center', flexDirection: 'column'}}
    >
      <Reveal
        delay={0}
        style={{fontSize: 36, color: COLORS.accent, fontWeight: 700, letterSpacing: 4}}
      >
        東大数学 単元別講義 ｜ 第1回
      </Reveal>
      <Reveal delay={12} style={{fontSize: 160, fontWeight: 900, marginTop: 16}}>
        整数問題
      </Reveal>
      <Reveal delay={36} style={{fontSize: 44, color: COLORS.muted, marginTop: 24}}>
        「整数である」ことを武器にする
      </Reveal>
    </AbsoluteFill>
  </SceneFrame>
);

const PointCard: React.FC<{point: Point; index: number; delay: number}> = ({
  point,
  index,
  delay,
}) => (
  <Reveal
    delay={delay}
    style={{
      background: COLORS.panel,
      borderRadius: 24,
      padding: '44px 56px',
      borderTop: `8px solid ${COLORS.accent}`,
    }}
  >
    <div style={{fontSize: 30, color: COLORS.accent, fontWeight: 700}}>
      {String(index + 1).padStart(2, '0')}
    </div>
    <div style={{fontSize: 50, fontWeight: 900, marginTop: 8}}>{point.title}</div>
    <div style={{fontSize: 36, color: COLORS.muted, marginTop: 20, lineHeight: 1.6}}>
      {point.body}
    </div>
  </Reveal>
);

export const ConceptScene: React.FC = () => (
  <SceneFrame durationInFrames={CONCEPT_FRAMES}>
    <AbsoluteFill style={{padding: '150px 140px 100px', display: 'flex', flexDirection: 'column'}}>
      <Reveal delay={0} style={{fontSize: 68, fontWeight: 900}}>
        整数問題の4つの見方
      </Reveal>
      <div
        style={{
          marginTop: 56,
          display: 'grid',
          gridTemplateColumns: '1fr 1fr',
          gap: 40,
        }}
      >
        {CONCEPTS.map((point, i) => (
          <PointCard
            key={point.title}
            point={point}
            index={i}
            delay={CARD_LEAD + i * CARD_STEP}
          />
        ))}
      </div>
    </AbsoluteFill>
  </SceneFrame>
);

export const ExampleScene: React.FC<{example: Example}> = ({example}) => {
  const answerDelay = EXAMPLE_LEAD + example.steps.length * STEP_FRAMES;

  return (
    <SceneFrame durationInFrames={exampleFrames(example)}>
      <AbsoluteFill
        style={{padding: '150px 140px 100px', display: 'flex', flexDirection: 'column'}}
      >
        <Reveal delay={0} style={{display: 'flex', alignItems: 'center', gap: 28}}>
          <div
            style={{
              background: COLORS.accent,
              color: COLORS.bgTop,
              fontWeight: 900,
              fontSize: 40,
              padding: '8px 32px',
              borderRadius: 999,
            }}
          >
            {example.badge}
          </div>
          <div style={{fontSize: 52, fontWeight: 700}}>{example.title}</div>
        </Reveal>

        <Reveal
          delay={12}
          style={{
            marginTop: 40,
            background: COLORS.panel,
            borderLeft: `10px solid ${COLORS.accent}`,
            borderRadius: 18,
            padding: '36px 56px',
            fontSize: 46,
            lineHeight: 1.6,
          }}
        >
          {example.problem.map((line) => (
            <div key={line}>{line}</div>
          ))}
        </Reveal>

        <div style={{marginTop: 40, display: 'flex', flexDirection: 'column', gap: 24}}>
          {example.steps.map((step, i) => (
            <Reveal
              key={step}
              delay={EXAMPLE_LEAD + i * STEP_FRAMES}
              style={{display: 'flex', alignItems: 'center', gap: 32, fontSize: 40}}
            >
              <div
                style={{
                  flex: '0 0 auto',
                  width: 56,
                  height: 56,
                  borderRadius: '50%',
                  border: `4px solid ${COLORS.accent}`,
                  color: COLORS.accent,
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  fontSize: 36,
                  fontWeight: 700,
                }}
              >
                {i + 1}
              </div>
              <div>{step}</div>
            </Reveal>
          ))}
        </div>

        <Reveal
          delay={answerDelay}
          style={{
            marginTop: 40,
            background: COLORS.accent,
            color: COLORS.bgTop,
            borderRadius: 18,
            padding: '28px 56px',
            fontSize: 48,
            fontWeight: 900,
          }}
        >
          答え：{example.answer}
        </Reveal>
      </AbsoluteFill>
    </SceneFrame>
  );
};

export const SummaryScene: React.FC = () => (
  <SceneFrame durationInFrames={SUMMARY_FRAMES}>
    <AbsoluteFill style={{padding: '150px 140px 100px', display: 'flex', flexDirection: 'column'}}>
      <Reveal delay={0} style={{fontSize: 68, fontWeight: 900}}>
        まとめ：整数問題の3つの型
      </Reveal>
      <div style={{marginTop: 56, display: 'flex', flexDirection: 'column', gap: 36}}>
        {SUMMARY.map((point, i) => (
          <Reveal
            key={point.title}
            delay={CARD_LEAD + i * CARD_STEP}
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: 48,
              background: COLORS.panel,
              borderRadius: 24,
              padding: '40px 56px',
            }}
          >
            <div style={{fontSize: 90, fontWeight: 900, color: COLORS.accent, minWidth: 90}}>
              {i + 1}
            </div>
            <div>
              <div style={{fontSize: 50, fontWeight: 900}}>{point.title}</div>
              <div style={{fontSize: 36, color: COLORS.muted, marginTop: 14}}>{point.body}</div>
            </div>
          </Reveal>
        ))}
      </div>
    </AbsoluteFill>
  </SceneFrame>
);
