import React from 'react';
import {
  AbsoluteFill,
  Audio,
  CalculateMetadataFunction,
  Sequence,
  staticFile,
  Video,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import {BackgroundMusic, Reveal, SceneFrame} from './components';
import {
  LectureData,
  LectureExample,
  LectureMethod,
  LectureScene,
  LectureSection,
} from './lecture-types';
import {COLORS, FONT_FAMILY, FPS, HEIGHT, WIDTH} from './theme';

const DEFAULT_SECONDS: Record<LectureScene['kind'], number> = {
  title: 8,
  prerequisite: 18,
  'base-explanation': 30,
  'base-example': 28,
  'base-summary': 18,
  'application-explanation': 30,
  'application-example': 28,
  'application-summary': 18,
  ending: 12,
  section: 12,
  method: 18,
  flowchart: 24,
  example: 28,
  diagram: 24,
  summary: 12,
};

export const splitJapaneseSubtitle = (text: string, maxLength = 18): string[] => {
  const clean = text.replace(/\s+/g, ' ').trim();
  if (!clean) {
    return [];
  }

  const lines: string[] = [];
  let remaining = clean;
  while (remaining.length > maxLength) {
    const window = remaining.slice(0, maxLength + 5);
    let splitAt = -1;
    for (const marker of ['。', '、', '！', '？', ' ', '）', '）']) {
      const markerIndex = window.lastIndexOf(marker);
      if (markerIndex >= 10 && markerIndex > splitAt) {
        splitAt = markerIndex + 1;
      }
    }
    if (splitAt < 10) {
      splitAt = maxLength;
    }
    lines.push(remaining.slice(0, splitAt).trim());
    remaining = remaining.slice(splitAt).trim();
  }
  if (remaining) {
    lines.push(remaining);
  }
  return lines;
};

export const DEFAULT_LECTURE: LectureData = {
  status: 'structured',
  title: '講義テンプレート',
  unit: '単元名',
  summary: '基礎汎用から応用へ、判断規則で解法を選ぶ',
  target_level: '',
  prerequisites: [],
  normalization_notes: [],
  sections: [],
  examples: [],
  flowchart: [],
  remotion: {
    width: WIDTH,
    height: HEIGHT,
    fps: FPS,
    duration_seconds: 60,
    bgm: {
      file: 'FutureJuice.mp3',
      volume: 0.12,
      loop_duration_seconds: 104.220708,
      fade_in_seconds: 2,
      fade_out_seconds: 3,
      loop: true,
    },
    scenes: [
      {
        kind: 'title',
        title: '講義テンプレート',
        body: ['基礎汎用 → 応用', '判断フローチャートで解法を選ぶ'],
      },
      {
        kind: 'summary',
        title: 'まとめ',
        body: ['基礎汎用を確認', '応用の判断条件を確認'],
      },
    ],
  },
};

const Header: React.FC<{lecture: LectureData}> = ({lecture}) => (
  <div
    style={{
      position: 'absolute',
      top: 52,
      left: 140,
      right: 140,
      display: 'flex',
      justifyContent: 'space-between',
      alignItems: 'center',
      zIndex: 10,
    }}
  >
    <div style={{fontSize: 28, color: COLORS.muted, fontWeight: 700}}>
      {lecture.unit || lecture.title}
    </div>
  </div>
);

const SubtitleBar: React.FC<{text?: string}> = ({text}) => {
  if (!text) {
    return null;
  }

  return (
    <div
      style={{
        position: 'absolute',
        left: 180,
        right: 180,
        bottom: 56,
        zIndex: 30,
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        gap: 8,
      }}
    >
      <div
        style={{
          maxWidth: 1380,
          background: 'rgba(23,32,51,0.92)',
          color: '#ffffff',
          borderRadius: 12,
          padding: '14px 28px',
          fontSize: 34,
          lineHeight: 1.35,
          textAlign: 'center',
          boxShadow: '0 8px 24px rgba(23,32,51,0.18)',
        }}
      >
        {text}
      </div>
    </div>
  );
};

const CoordinateDiagram: React.FC<{
  scene: LectureScene;
}> = ({scene}) => {
  const diagram = scene.diagram;
  const width = 900;
  const height = 560;
  const originX = 450;
  const originY = 280;
  const scale = 92;

  return (
    <div
      style={{
        position: 'relative',
        width,
        height,
        background: '#ffffff',
        borderRadius: 24,
        border: '2px solid #dbe4ef',
        boxShadow: '0 18px 60px rgba(37,99,235,0.10)',
        overflow: 'hidden',
      }}
    >
      {[-4, -3, -2, -1, 1, 2, 3, 4].map((tick) => (
        <React.Fragment key={tick}>
          <div
            style={{
              position: 'absolute',
              left: originX + tick * scale,
              top: 0,
              height,
              width: 1,
              background: '#eef2f7',
            }}
          />
          <div
            style={{
              position: 'absolute',
              left: 0,
              top: originY - tick * scale,
              width,
              height: 1,
              background: '#eef2f7',
            }}
          />
        </React.Fragment>
      ))}
      <div
        style={{
          position: 'absolute',
          left: 0,
          top: originY,
          width,
          height: 3,
          background: COLORS.text,
        }}
      />
      <div
        style={{
          position: 'absolute',
          left: originX,
          top: 0,
          width: 3,
          height,
          background: COLORS.text,
        }}
      />
      <div style={{position: 'absolute', left: originX + 18, top: 18, fontSize: 32}}>y</div>
      <div
        style={{position: 'absolute', left: width - 38, top: originY + 14, fontSize: 32}}
      >
        x
      </div>
      {diagram?.points?.map((point) => {
        const x = originX + point.x * scale;
        const y = originY - point.y * scale;
        return (
          <React.Fragment key={`${point.x}-${point.y}-${point.label}`}>
            <div
              style={{
                position: 'absolute',
                left: x - 10,
                top: y - 10,
                width: 20,
                height: 20,
                borderRadius: '999px',
                background: COLORS.accent,
                boxShadow: '0 0 0 7px rgba(37,99,235,0.12)',
              }}
            />
            <div
              style={{
                position: 'absolute',
                left: x + 12,
                top: y - 42,
                fontSize: 26,
                fontWeight: 900,
              }}
            >
              {point.label}
            </div>
          </React.Fragment>
        );
      })}
    </div>
  );
};

const DiagramPanel: React.FC<{scene: LectureScene}> = ({scene}) => {
  const diagram = scene.diagram;

  if (!diagram) {
    return null;
  }

  if (diagram.kind === 'graph' || diagram.kind === 'coordinate') {
    return (
      <div style={{display: 'flex', gap: 44, alignItems: 'center'}}>
        <CoordinateDiagram scene={scene} />
        <div style={{width: 420}}>
          {diagram.title ? (
            <div style={{fontSize: 44, fontWeight: 900, marginBottom: 28}}>
              {diagram.title}
            </div>
          ) : null}
          {diagram.equations?.map((equation) => (
            <Reveal
              key={equation}
              delay={30}
              style={{
                background: '#eff6ff',
                borderLeft: `8px solid ${COLORS.accent}`,
                borderRadius: 14,
                padding: '22px 28px',
                fontSize: 38,
                marginTop: 16,
              }}
            >
              {equation}
            </Reveal>
          ))}
        </div>
      </div>
    );
  }

  if (diagram.kind === 'mapping' || diagram.kind === 'arrow') {
    return (
      <div
        style={{
          display: 'flex',
          flexDirection: 'column',
          gap: 24,
          background: COLORS.panel,
          borderRadius: 24,
          border: '2px solid #dbe4ef',
          padding: '44px 56px',
          width: 1320,
        }}
      >
        {diagram.title ? (
          <div style={{fontSize: 44, fontWeight: 900}}>{diagram.title}</div>
        ) : null}
        {diagram.arrows?.map((arrow, index) => (
          <Reveal
            key={`${arrow.from}-${arrow.to}-${index}`}
            delay={20 + index * 18}
            style={{
              display: 'grid',
              gridTemplateColumns: '1fr 260px 1fr',
              alignItems: 'center',
              gap: 20,
              fontSize: 36,
            }}
          >
            <div
              style={{
                background: '#eff6ff',
                borderRadius: 16,
                padding: '20px 24px',
                textAlign: 'center',
                fontWeight: 900,
              }}
            >
              {arrow.from}
            </div>
            <div style={{textAlign: 'center', color: COLORS.accent, fontWeight: 900}}>
              → {arrow.label || '写像'}
            </div>
            <div
              style={{
                background: '#fff7ed',
                borderRadius: 16,
                padding: '20px 24px',
                textAlign: 'center',
                fontWeight: 900,
              }}
            >
              {arrow.to}
            </div>
          </Reveal>
        ))}
      </div>
    );
  }

  if (diagram.kind === 'table') {
    return (
      <div
        style={{
          background: COLORS.panel,
          borderRadius: 24,
          border: '2px solid #dbe4ef',
          padding: '36px',
          width: 1320,
        }}
      >
        {diagram.title ? (
          <div style={{fontSize: 44, fontWeight: 900, marginBottom: 24}}>
            {diagram.title}
          </div>
        ) : null}
        {diagram.rows?.map((row, rowIndex) => (
          <div
            key={rowIndex}
            style={{
              display: 'grid',
              gridTemplateColumns: `repeat(${Math.max(row.length, 1)}, 1fr)`,
              borderTop: rowIndex === 0 ? 'none' : '1px solid #dbe4ef',
            }}
          >
            {row.map((cell, columnIndex) => (
              <div
                key={`${rowIndex}-${columnIndex}-${cell}`}
                style={{
                  background: rowIndex === 0 ? '#eff6ff' : '#ffffff',
                  borderRight: '1px solid #dbe4ef',
                  padding: '18px 24px',
                  fontSize: 30,
                  fontWeight: rowIndex === 0 ? 900 : 700,
                  textAlign: 'center',
                }}
              >
                {cell}
              </div>
            ))}
          </div>
        ))}
      </div>
    );
  }

  return (
    <div
      style={{
        width: 1320,
        background: COLORS.panel,
        borderRadius: 24,
        border: '2px solid #dbe4ef',
        padding: '48px 64px',
      }}
    >
      {diagram.title ? (
        <div style={{fontSize: 44, fontWeight: 900, marginBottom: 28}}>
          {diagram.title}
        </div>
      ) : null}
      {diagram.equations?.map((equation) => (
        <div
          key={equation}
          style={{
            borderBottom: '1px solid #dbe4ef',
            padding: '18px 0',
            fontSize: 42,
          }}
        >
          {equation}
        </div>
      ))}
    </div>
  );
};

const TitleScene: React.FC<{lecture: LectureData; scene: LectureScene}> = ({
  lecture,
  scene,
}) => (
  <AbsoluteFill style={{justifyContent: 'center', alignItems: 'center', textAlign: 'center'}}>
    <Reveal delay={0} style={{fontSize: 36, color: COLORS.accent, fontWeight: 700, letterSpacing: 4}}>
      {lecture.unit || '講義'}
    </Reveal>
    <Reveal delay={12} style={{fontSize: 112, fontWeight: 900, marginTop: 20}}>
      {scene.title || lecture.title}
    </Reveal>
    {scene.body.map((line, index) => (
      <Reveal
        key={`${line}-${index}`}
        delay={36 + index * 12}
        style={{fontSize: 38, color: COLORS.muted, marginTop: index === 0 ? 24 : 8}}
      >
        {line}
      </Reveal>
    ))}
  </AbsoluteFill>
);

const PrerequisiteScene: React.FC<{
  lecture: LectureData;
  scene: LectureScene;
}> = ({lecture, scene}) => (
  <AbsoluteFill
    style={{padding: '150px 140px 120px', display: 'flex', flexDirection: 'column'}}
  >
    <Reveal delay={0} style={{fontSize: 64, fontWeight: 900}}>
      {scene.title || 'この講義を見る前に必要な知識'}
    </Reveal>
    <Reveal
      delay={18}
      style={{
        marginTop: 24,
        fontSize: 34,
        color: COLORS.muted,
        lineHeight: 1.6,
      }}
    >
      不安な項目があれば、概要欄の前提知識一覧と説明を確認してください。
    </Reveal>
    <div
      style={{
        display: 'grid',
        gridTemplateColumns: 'repeat(2, 1fr)',
        gap: 28,
        marginTop: 44,
      }}
    >
      {(lecture.prerequisites?.length
        ? lecture.prerequisites
        : scene.body.map((title, index) => ({
            id: `prerequisite-${index}`,
            title,
            description: 'この講義を理解するための前提知識',
            overview_video_url: undefined,
          }))
      ).map((prerequisite, index) => (
        <Reveal
          key={prerequisite.id}
          delay={36 + index * 18}
          style={{
            minHeight: 180,
            background: COLORS.panel,
            borderRadius: 24,
            borderLeft: `8px solid ${COLORS.accent}`,
            padding: '34px 40px',
            boxShadow: '0 12px 40px rgba(37,99,235,0.08)',
          }}
        >
          <div style={{fontSize: 28, color: COLORS.accent, fontWeight: 900}}>
            前提 {String(index + 1).padStart(2, '0')}
          </div>
          <div style={{fontSize: 42, fontWeight: 900, marginTop: 12}}>
            {prerequisite.title}
          </div>
          <div style={{fontSize: 28, color: COLORS.muted, marginTop: 14, lineHeight: 1.5}}>
            {prerequisite.description}
          </div>
          {prerequisite.overview_video_url ? (
            <div style={{fontSize: 24, color: COLORS.accent, marginTop: 12, fontWeight: 800}}>
              概要欄の解説動画へ
            </div>
          ) : null}
        </Reveal>
      ))}
    </div>
  </AbsoluteFill>
);

const SectionScene: React.FC<{lecture: LectureData; scene: LectureScene}> = ({
  lecture,
  scene,
}) => {
  const section = lecture.sections.find((item) => item.title === scene.title);
  const category = scene.kind === 'base-explanation'
    ? '基礎汎用解説'
    : scene.kind === 'application-explanation'
      ? '応用解説'
      : section?.type === 'base'
        ? '基礎汎用'
        : section?.type === 'application'
          ? '応用'
          : 'まとめ';

  return (
    <AbsoluteFill
      style={{padding: '150px 140px 90px', display: 'flex', flexDirection: 'column'}}
    >
      <Reveal
        delay={0}
        style={{
          display: 'inline-flex',
          width: 'fit-content',
          padding: '10px 28px',
          borderRadius: 999,
          background: COLORS.accent,
          color: '#ffffff',
          fontSize: 34,
          fontWeight: 900,
        }}
      >
        {category}
      </Reveal>
      <Reveal delay={12} style={{fontSize: 64, fontWeight: 900, marginTop: 24}}>
        {scene.title}
      </Reveal>
      <div style={{display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 32, marginTop: 48}}>
        {(section?.methods.length ? section.methods : scene.body.map((body) => ({
          id: body,
          title: body,
          recognition: '',
          procedure: [],
          caution: [],
          example_ids: [],
        }))).map((method, index) => (
          <Reveal
            key={method.id || method.title}
            delay={36 + index * 18}
            style={{
              minHeight: 180,
              background: COLORS.panel,
              borderRadius: 24,
              borderTop: `8px solid ${COLORS.accent}`,
              padding: '36px 44px',
            }}
          >
            <div style={{fontSize: 28, color: COLORS.accent, fontWeight: 900}}>
              {String(index + 1).padStart(2, '0')}
            </div>
            <div style={{fontSize: 42, fontWeight: 900, marginTop: 12}}>{method.title}</div>
            {method.recognition ? (
              <div style={{fontSize: 28, color: COLORS.muted, marginTop: 16, lineHeight: 1.5}}>
                見分け方：{method.recognition}
              </div>
            ) : null}
          </Reveal>
        ))}
      </div>
    </AbsoluteFill>
  );
};

const MethodScene: React.FC<{
  lecture: LectureData;
  scene: LectureScene;
}> = ({lecture, scene}) => {
  const methods = lecture.sections.flatMap((section) => section.methods);
  const method = methods.find((item) => item.id === scene.method_id);
  const body = scene.body;

  return (
    <AbsoluteFill
      style={{padding: '150px 140px 90px', display: 'flex', flexDirection: 'column'}}
    >
      <Reveal delay={0} style={{fontSize: 64, fontWeight: 900}}>
        {scene.title || method?.title || '手法'}
      </Reveal>
      {method?.recognition ? (
        <Reveal
          delay={18}
          style={{
            marginTop: 32,
            background: COLORS.panel,
            borderLeft: `10px solid ${COLORS.accent}`,
            borderRadius: 18,
            padding: '26px 48px',
            fontSize: 36,
          }}
        >
          問題で何を見る？　{method.recognition}
        </Reveal>
      ) : null}
      <div style={{display: 'flex', flexDirection: 'column', gap: 18, marginTop: 34}}>
        {(method?.procedure.length ? method.procedure : body).map((step, index) => (
          <Reveal
            key={`${step}-${index}`}
            delay={48 + index * 18}
            style={{display: 'flex', alignItems: 'center', gap: 24, fontSize: 38}}
          >
            <div
              style={{
                flex: '0 0 auto',
                width: 54,
                height: 54,
                borderRadius: '50%',
                border: `4px solid ${COLORS.accent}`,
                color: COLORS.accent,
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                fontWeight: 900,
              }}
            >
              {index + 1}
            </div>
            <div>{step}</div>
          </Reveal>
        ))}
      </div>
      {method?.caution.length ? (
        <Reveal
          delay={60 + (method.procedure.length || body.length) * 18}
          style={{
            marginTop: 28,
            background: '#fff7ed',
            borderRadius: 18,
            border: '2px solid #fb923c',
            padding: '22px 36px',
            fontSize: 30,
          }}
        >
          注意：{method.caution.join('／')}
        </Reveal>
      ) : null}
    </AbsoluteFill>
  );
};

const FlowchartScene: React.FC<{lecture: LectureData; scene: LectureScene}> = ({
  lecture,
  scene,
}) => (
  <AbsoluteFill
    style={{padding: '150px 140px 90px', display: 'flex', flexDirection: 'column'}}
  >
    <Reveal delay={0} style={{fontSize: 64, fontWeight: 900}}>
      {scene.title}
    </Reveal>
    <div style={{display: 'flex', flexDirection: 'column', gap: 18, marginTop: 44}}>
      {lecture.flowchart.map((node, index) => (
        <Reveal
          key={node.id}
          delay={24 + index * 24}
          style={{
            display: 'grid',
            gridTemplateColumns: '90px 1fr 210px 210px',
            alignItems: 'center',
            gap: 24,
            background: COLORS.panel,
            borderRadius: 20,
            padding: '24px 32px',
            fontSize: 32,
          }}
        >
          <div
            style={{
              width: 58,
              height: 58,
              borderRadius: '50%',
              background: COLORS.accent,
              color: '#ffffff',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              fontWeight: 900,
            }}
          >
            {index + 1}
          </div>
          <div style={{fontWeight: 800}}>{node.question}</div>
          <div style={{color: '#15803d'}}>YES → {node.yes}</div>
          <div style={{color: '#b91c1c'}}>NO → {node.no}</div>
        </Reveal>
      ))}
      {!lecture.flowchart.length && scene.body.map((line, index) => (
        <Reveal
          key={line}
          delay={24 + index * 24}
          style={{
            background: COLORS.panel,
            borderRadius: 20,
            padding: '24px 32px',
            fontSize: 34,
          }}
        >
          {line}
        </Reveal>
      ))}
    </div>
  </AbsoluteFill>
);

const ExampleScene: React.FC<{lecture: LectureData; scene: LectureScene}> = ({
  lecture,
  scene,
}) => {
  const example: LectureExample | undefined =
    lecture.examples.find((item) => item.id === scene.example_id);
  const category = scene.kind === 'application-example'
    ? '応用例題'
    : scene.kind === 'base-example'
      ? '基礎汎用例題'
      : lecture.sections
          .filter((section) => section.methods.some((method) =>
            example?.method_ids.includes(method.id),
          ))
          .some((section) => section.type === 'application')
        ? '応用例題'
        : '基礎汎用例題';

  return (
    <AbsoluteFill
      style={{padding: '150px 140px 90px', display: 'flex', flexDirection: 'column'}}
    >
      <Reveal delay={0} style={{display: 'flex', alignItems: 'center', gap: 24}}>
        <div
          style={{
            background: COLORS.accent,
            color: '#ffffff',
            borderRadius: 999,
            padding: '10px 28px',
            fontSize: 34,
            fontWeight: 900,
          }}
        >
          {category}
        </div>
        {example?.problem_source ? (
          <div
            style={{
              background: '#eff6ff',
              color: COLORS.accent,
              borderRadius: 999,
              padding: '8px 20px',
              fontSize: 28,
              fontWeight: 900,
            }}
          >
            {example.problem_source.type === 'past_paper'
              ? `大学過去問${example.problem_source.source_label ? ` ｜ ${example.problem_source.source_label}` : ''}`
              : '講義演習'}
          </div>
        ) : null}
        <div style={{fontSize: 50, fontWeight: 900}}>
          {scene.title || example?.title || '例題'}
        </div>
      </Reveal>
      <Reveal
        delay={18}
        style={{
          marginTop: 28,
          background: COLORS.panel,
          borderLeft: `10px solid ${COLORS.accent}`,
          borderRadius: 18,
          padding: '26px 48px',
          fontSize: 40,
          lineHeight: 1.5,
        }}
      >
        {(example?.problem.length ? example.problem : scene.body).map((line) => (
          <div key={line}>{line}</div>
        ))}
      </Reveal>
      <div style={{display: 'flex', flexDirection: 'column', gap: 16, marginTop: 28}}>
        {(example?.steps || []).map((step, index) => (
          <Reveal
            key={`${step}-${index}`}
            delay={60 + index * 20}
            style={{display: 'flex', alignItems: 'center', gap: 24, fontSize: 34}}
          >
            <div
              style={{
                width: 52,
                height: 52,
                borderRadius: '50%',
                border: `4px solid ${COLORS.accent}`,
                color: COLORS.accent,
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                fontWeight: 900,
              }}
            >
              {index + 1}
            </div>
            <div>{step}</div>
          </Reveal>
        ))}
      </div>
      {example?.answer ? (
        <Reveal
          delay={60 + example.steps.length * 20}
          style={{
            marginTop: 28,
            background: COLORS.accent,
            color: '#ffffff',
            borderRadius: 18,
            padding: '22px 48px',
            fontSize: 42,
            fontWeight: 900,
          }}
        >
          答え：{example.answer}
        </Reveal>
      ) : null}
    </AbsoluteFill>
  );
};

const SummaryScene: React.FC<{lecture: LectureData; scene: LectureScene}> = ({
  lecture,
  scene,
}) => (
  <AbsoluteFill
    style={{justifyContent: 'center', alignItems: 'center', flexDirection: 'column'}}
  >
    <Reveal delay={0} style={{fontSize: 58, color: COLORS.accent, fontWeight: 900}}>
      {scene.title || 'まとめ'}
    </Reveal>
    <Reveal
      delay={24}
      style={{
        marginTop: 48,
        minWidth: 1200,
        background: COLORS.panel,
        borderRadius: 24,
        boxShadow: '0 24px 80px rgba(37,99,235,0.12)',
        padding: '50px 80px',
        textAlign: 'center',
      }}
    >
      <div style={{fontSize: 62, fontWeight: 900}}>
        {scene.body[0] || lecture.summary || '基礎汎用から応用へ'}
      </div>
      {scene.body.slice(1).map((line) => (
        <div key={line} style={{fontSize: 36, color: COLORS.muted, marginTop: 18}}>
          {line}
        </div>
      ))}
    </Reveal>
  </AbsoluteFill>
);

const SceneByKind: React.FC<{
  lecture: LectureData;
  scene: LectureScene;
  durationInFrames: number;
}> = ({lecture, scene, durationInFrames}) => {
  const frame = useCurrentFrame();
  const fps = lecture.remotion.fps || FPS;
  const pauseFrames = Math.round(
    (scene.voicevox?.pause_before_seconds ?? 0.18) * fps,
  );
  const activeFrames = Math.max(1, durationInFrames - pauseFrames);
  const captionSource = scene.reading_text?.trim()
    || scene.narration
    || scene.subtitle?.join('')
    || '';
  const captions = splitJapaneseSubtitle(captionSource);
  const weights = captions.map((caption) =>
    Math.max(1, caption.length)
      + (caption.match(/[、,]/g)?.length ?? 0) * 2
      + (caption.match(/[。！？.!?]/g)?.length ?? 0) * 4,
  );
  const totalWeight = weights.reduce((sum, weight) => sum + weight, 0);
  let subtitleText: string | undefined;
  if (totalWeight > 0 && frame >= pauseFrames) {
    const position = Math.min(
      (frame - pauseFrames) / activeFrames,
      0.999999,
    ) * totalWeight;
    let accumulated = 0;
    const captionIndex = weights.findIndex((weight) => {
      accumulated += weight;
      return position < accumulated;
    });
    subtitleText = captions[Math.max(captionIndex, 0)];
  }

  return (
  <SceneFrame durationInFrames={durationInFrames}>
    <Header lecture={lecture} />
    {scene.kind === 'title' ? <TitleScene lecture={lecture} scene={scene} /> : null}
    {scene.kind === 'prerequisite' ? <PrerequisiteScene lecture={lecture} scene={scene} /> : null}
    {scene.kind === 'section' ? <SectionScene lecture={lecture} scene={scene} /> : null}
    {scene.kind === 'base-explanation' || scene.kind === 'application-explanation'
      ? <SectionScene lecture={lecture} scene={scene} />
      : null}
    {scene.kind === 'method' ? <MethodScene lecture={lecture} scene={scene} /> : null}
    {scene.kind === 'flowchart' ? <FlowchartScene lecture={lecture} scene={scene} /> : null}
    {scene.kind === 'example' ? <ExampleScene lecture={lecture} scene={scene} /> : null}
    {scene.kind === 'base-example' || scene.kind === 'application-example'
      ? <ExampleScene lecture={lecture} scene={scene} />
      : null}
    {scene.kind === 'diagram' ? (
      <AbsoluteFill
        style={{padding: '150px 140px 120px', display: 'flex', flexDirection: 'column'}}
      >
        <Reveal delay={0} style={{fontSize: 64, fontWeight: 900}}>
          {scene.title}
        </Reveal>
        <div
          style={{
            flex: 1,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            marginTop: 32,
          }}
        >
          {scene.manim?.file ? (
            <Video
              src={staticFile(scene.manim.file)}
              volume={0}
              loop
              style={{
                width: 1320,
                height: 742,
                borderRadius: 24,
                background: '#ffffff',
                boxShadow: '0 18px 60px rgba(37,99,235,0.10)',
              }}
            />
          ) : (
            <DiagramPanel scene={scene} />
          )}
        </div>
      </AbsoluteFill>
    ) : null}
    {scene.kind === 'summary'
      || scene.kind === 'base-summary'
      || scene.kind === 'application-summary'
      || scene.kind === 'ending'
      ? <SummaryScene lecture={lecture} scene={scene} />
      : null}
    <SubtitleBar text={subtitleText} />
  </SceneFrame>
  );
};

export const getLectureTimeline = (lecture: LectureData) => {
  const fps = lecture.remotion.fps || FPS;
  const scenes = lecture.remotion.scenes.length
    ? lecture.remotion.scenes
    : [{kind: 'title' as const, title: lecture.title, body: [lecture.summary]}];
  const sceneSeconds = scenes.map((scene) => {
    if (scene.voicevox?.duration_seconds) {
      return Math.max(scene.voicevox.duration_seconds, 0.1);
    }
    if (scene.duration_seconds) {
      return Math.max(scene.duration_seconds, 0.1);
    }
    if (scene.narration) {
      const estimated = 1.2 + scene.narration.length / 5.5;
      return Math.max(estimated, DEFAULT_SECONDS[scene.kind]);
    }
    return DEFAULT_SECONDS[scene.kind];
  });
  const exactFrames = sceneSeconds.map((seconds) => seconds * fps);
  const frames = exactFrames.map((value) => Math.max(1, Math.floor(value)));
  const totalFrames = Math.max(
    frames.length,
    Math.round(sceneSeconds.reduce((sum, value) => sum + value, 0) * fps),
  );
  const remainingFrames = totalFrames - frames.reduce((sum, value) => sum + value, 0);
  const frameRemainders = exactFrames
    .map((value, index) => ({index, remainder: value - Math.floor(value)}))
    .sort((left, right) => right.remainder - left.remainder);
  for (let index = 0; index < remainingFrames; index += 1) {
    const frameIndex = frameRemainders[index % frameRemainders.length].index;
    frames[frameIndex] += 1;
  }
  return {fps, totalFrames, scenes, frames, sceneSeconds};
};

export const calculateLectureMetadata: CalculateMetadataFunction<LectureData> = ({
  props,
}) => {
  const lecture = props;
  const timeline = getLectureTimeline(lecture);
  return {
    durationInFrames: timeline.totalFrames,
    fps: timeline.fps,
    width: lecture.remotion.width || WIDTH,
    height: lecture.remotion.height || HEIGHT,
    props,
  };
};

export const LectureTemplate: React.FC<LectureData> = (lecture) => {
  const frame = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();
  const {scenes, frames} = getLectureTimeline(lecture);
  let start = 0;

  return (
    <AbsoluteFill
      style={{
        fontFamily: FONT_FAMILY,
        width: lecture.remotion.width || WIDTH,
        height: lecture.remotion.height || HEIGHT,
      }}
    >
      <BackgroundMusic settings={lecture.remotion.bgm} />
      {scenes.map((scene, index) => {
        const sceneFrames = frames[index] || 1;
        const from = start;
        start += sceneFrames;
        return (
          <Sequence
            key={`${scene.kind}-${index}-${scene.title}`}
            from={from}
            durationInFrames={sceneFrames}
          >
            {scene.voicevox?.audio_file ? (
              <Audio
                src={staticFile(scene.voicevox.audio_file)}
                volume={1}
              />
            ) : null}
            <SceneByKind
              lecture={lecture}
              scene={scene}
              durationInFrames={sceneFrames}
            />
          </Sequence>
        );
      })}
      <div
        style={{
          position: 'absolute',
          left: 0,
          bottom: 0,
          height: 8,
          width: (frame / durationInFrames) * (lecture.remotion.width || WIDTH),
          background: COLORS.accent,
          zIndex: 20,
        }}
      />
    </AbsoluteFill>
  );
};
