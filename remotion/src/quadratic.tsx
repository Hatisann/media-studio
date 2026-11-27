import React from 'react';
import {AbsoluteFill, Sequence, useCurrentFrame, useVideoConfig} from 'remotion';
import {Reveal, SceneFrame} from './components';
import {COLORS, FONT_FAMILY, FPS, HEIGHT, WIDTH} from './theme';

const sec = (seconds: number) => seconds * FPS;

const TITLE_FRAMES = sec(5);
const GUIDE_FRAMES = sec(12);
const SOLUTION_FRAMES = sec(33);
const SUMMARY_FRAMES = sec(10);

const TitleFrame: React.FC = () => (
  <SceneFrame durationInFrames={TITLE_FRAMES}>
    <AbsoluteFill
      style={{justifyContent: 'center', alignItems: 'center', flexDirection: 'column'}}
    >
      <Reveal delay={0} style={{fontSize: 36, color: COLORS.accent, fontWeight: 700, letterSpacing: 4}}>
        AI-MEDIA-STUDIO ｜ 1分講義
      </Reveal>
      <Reveal delay={12} style={{fontSize: 112, fontWeight: 900, marginTop: 20}}>
        二次関数の最小値
      </Reveal>
      <Reveal delay={36} style={{fontSize: 42, color: COLORS.muted, marginTop: 24}}>
        平方完成で頂点を読む
      </Reveal>
    </AbsoluteFill>
  </SceneFrame>
);

const GuideFrame: React.FC = () => (
  <SceneFrame durationInFrames={GUIDE_FRAMES}>
    <AbsoluteFill style={{padding: '150px 140px 90px', flexDirection: 'column', display: 'flex'}}>
      <Reveal delay={0} style={{fontSize: 64, fontWeight: 900}}>
        この問題で使う考え方
      </Reveal>
      <Reveal
        delay={30}
        style={{
          marginTop: 64,
          display: 'flex',
          gap: 40,
        }}
      >
        {[
          ['1', '平方完成', 'x の形を寄せる'],
          ['2', '頂点を読む', '(p, q) が答え'],
          ['3', '符号で判断', '下凸なら最小'],
        ].map(([number, title, body]) => (
          <div
            key={number}
            style={{
              flex: 1,
              height: 420,
              borderRadius: 24,
              background: COLORS.panel,
              borderTop: `10px solid ${COLORS.accent}`,
              padding: '52px',
            }}
          >
            <div style={{fontSize: 34, color: COLORS.accent, fontWeight: 900}}>{number}</div>
            <div style={{fontSize: 48, fontWeight: 900, marginTop: 24}}>{title}</div>
            <div style={{fontSize: 34, color: COLORS.muted, marginTop: 24, lineHeight: 1.5}}>
              {body}
            </div>
          </div>
        ))}
      </Reveal>
    </AbsoluteFill>
  </SceneFrame>
);

const SolutionFrame: React.FC = () => (
  <SceneFrame durationInFrames={SOLUTION_FRAMES}>
    <AbsoluteFill style={{padding: '130px 140px 70px', display: 'flex', flexDirection: 'column'}}>
      <Reveal delay={0} style={{display: 'flex', alignItems: 'center', gap: 28}}>
        <div
          style={{
            background: COLORS.accent,
            color: '#ffffff',
            fontWeight: 900,
            fontSize: 38,
            padding: '10px 30px',
            borderRadius: 999,
          }}
        >
          例題
        </div>
        <div style={{fontSize: 50, fontWeight: 700}}>二次関数の最小値</div>
      </Reveal>

      <Reveal
        delay={18}
        style={{
          marginTop: 28,
          background: COLORS.panel,
          borderLeft: `10px solid ${COLORS.accent}`,
          borderRadius: 18,
          padding: '26px 52px',
          fontSize: 42,
          lineHeight: 1.5,
        }}
      >
        y = x² − 4x + 1 の最小値と、そのときの x を求めよ。
      </Reveal>

      <div style={{marginTop: 28, display: 'flex', flexDirection: 'column', gap: 20}}>
        {[
          'x² − 4x を変形して、y = (x − 2)² − 3',
          '(x − 2)² は常に 0 以上',
          'したがって、頂点は (2, −3)',
          'x = 2 のとき、最小値は −3',
        ].map((step, index) => (
          <Reveal
            key={step}
            delay={90 + index * 150}
            style={{display: 'flex', alignItems: 'center', gap: 24, fontSize: 38}}
          >
            <div
              style={{
                width: 54,
                height: 54,
                borderRadius: '50%',
                border: `4px solid ${COLORS.accent}`,
                color: COLORS.accent,
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                fontWeight: 800,
              }}
            >
              {index + 1}
            </div>
            <div>{step}</div>
          </Reveal>
        ))}
      </div>

      <Reveal
        delay={720}
        style={{
          marginTop: 28,
          background: COLORS.accent,
          color: '#ffffff',
          borderRadius: 18,
          padding: '22px 52px',
          fontSize: 44,
          fontWeight: 900,
        }}
      >
        答え：最小値 −3 ／ x = 2
      </Reveal>
    </AbsoluteFill>
  </SceneFrame>
);

const SummaryFrame: React.FC = () => (
  <SceneFrame durationInFrames={SUMMARY_FRAMES}>
    <AbsoluteFill
      style={{
        justifyContent: 'center',
        alignItems: 'center',
        flexDirection: 'column',
      }}
    >
      <Reveal delay={0} style={{fontSize: 58, color: COLORS.accent, fontWeight: 900}}>
        まとめ
      </Reveal>
      <Reveal
        delay={24}
        style={{
          marginTop: 48,
          background: COLORS.panel,
          borderRadius: 24,
          boxShadow: '0 24px 80px rgba(37,99,235,0.12)',
          padding: '50px 80px',
          textAlign: 'center',
        }}
      >
        <div style={{fontSize: 72, fontWeight: 900}}>平方完成 → 頂点が答え</div>
        <div style={{fontSize: 40, color: COLORS.muted, marginTop: 24}}>
          y = a(x − p)² + q の形に直そう
        </div>
      </Reveal>
    </AbsoluteFill>
  </SceneFrame>
);

export const QuadraticVideo: React.FC = () => {
  const frame = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();

  return (
    <AbsoluteFill style={{fontFamily: FONT_FAMILY, width: WIDTH, height: HEIGHT}}>
      <Sequence from={0} durationInFrames={TITLE_FRAMES}>
        <TitleFrame />
      </Sequence>
      <Sequence from={TITLE_FRAMES} durationInFrames={GUIDE_FRAMES}>
        <GuideFrame />
      </Sequence>
      <Sequence
        from={TITLE_FRAMES + GUIDE_FRAMES}
        durationInFrames={SOLUTION_FRAMES}
      >
        <SolutionFrame />
      </Sequence>
      <Sequence
        from={TITLE_FRAMES + GUIDE_FRAMES + SOLUTION_FRAMES}
        durationInFrames={SUMMARY_FRAMES}
      >
        <SummaryFrame />
      </Sequence>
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
