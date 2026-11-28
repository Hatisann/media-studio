import React, {useEffect, useRef} from 'react';
import {
  AbsoluteFill,
  Audio,
  interpolate,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import {COLORS, FONT_FAMILY} from './theme';
import {BackgroundMusicSettings} from './lecture-types';

const clampOpts = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;

export const fadeIn = (frame: number, start: number, length = 18) =>
  interpolate(frame, [start, start + length], [0, 1], clampOpts);

export const BackgroundMusic: React.FC<{
  settings?: BackgroundMusicSettings;
}> = ({settings}) => {
  const frame = useCurrentFrame();
  const {durationInFrames, fps} = useVideoConfig();
  const file = settings?.file ?? 'FutureJuice.mp3';
  const volume = settings?.volume ?? 0.12;
  const loop = settings?.loop ?? true;
  const loopFrames = (settings?.loop_duration_seconds ?? 104.220708) * fps;
  const fadeInFrames = (settings?.fade_in_seconds ?? 2) * fps;
  const fadeOutFrames = (settings?.fade_out_seconds ?? 3) * fps;
  const loopFrame = loop ? frame % loopFrames : frame;
  const loopFadeIn =
    fadeInFrames > 0 ? Math.min(loopFrame / fadeInFrames, 1) : 1;
  const loopFadeOut =
    loop && fadeOutFrames > 0
      ? Math.min((loopFrames - loopFrame) / fadeOutFrames, 1)
      : 1;
  const endingFade =
    fadeOutFrames > 0
      ? Math.min(Math.max((durationInFrames - frame - 1) / fadeOutFrames, 0), 1)
      : 1;

  return (
    <Audio
      src={staticFile(file)}
      volume={volume * Math.min(loopFadeIn, loopFadeOut, endingFade)}
      loop={loop}
    />
  );
};

export const Reveal: React.FC<{
  delay: number;
  children: React.ReactNode;
  style?: React.CSSProperties;
}> = ({delay, children, style}) => {
  const frame = useCurrentFrame();
  const progress = fadeIn(frame, delay);
  return (
    <div
      style={{
        opacity: progress,
        transform: `translateY(${(1 - progress) * 28}px)`,
        ...style,
      }}
    >
      {children}
    </div>
  );
};

export const SceneFrame: React.FC<{
  durationInFrames: number;
  children: React.ReactNode;
}> = ({durationInFrames, children}) => {
  const frame = useCurrentFrame();
  const frameRef = useRef<HTMLDivElement>(null);
  const frameOpacity = interpolate(
    frame,
    [durationInFrames - 12, durationInFrames],
    [1, 0],
    clampOpts,
  );
  const glowX = Math.sin(frame / 90) * 60;

  useEffect(() => {
    const root = frameRef.current;
    if (!root) {
      return;
    }

    const rootRect = root.getBoundingClientRect();
    const overflowItems = Array.from(root.querySelectorAll<HTMLElement>('div'))
      .map((element) => ({
        element,
        rect: element.getBoundingClientRect(),
      }))
      .filter(({rect}) =>
        rect.left < rootRect.left - 1
        || rect.right > rootRect.right + 1
        || rect.top < rootRect.top - 1
        || rect.bottom > rootRect.bottom + 1
      )
      .filter(({element, rect}) =>
        rect.width > 1
        && rect.height > 1
        && element.textContent?.trim()
      );

    if (overflowItems.length > 0) {
      const offenders = overflowItems
        .slice(0, 5)
        .map(({element}) => element.textContent?.trim().slice(0, 80) ?? '')
        .join(' | ');
      throw new Error(`Lecture layout overflow detected: ${offenders}`);
    }
  }, [frame]);

  return (
    <AbsoluteFill
      ref={frameRef}
      style={{
        fontFamily: FONT_FAMILY,
        color: COLORS.text,
        opacity: frameOpacity,
        background: `linear-gradient(160deg, ${COLORS.bgTop}, ${COLORS.bgBottom})`,
        overflow: 'hidden',
      }}
    >
      <div
        style={{
          position: 'absolute',
          width: 1200,
          height: 1200,
          right: -300 + glowX,
          top: -420,
          borderRadius: '50%',
          background:
            'radial-gradient(circle, rgba(37,99,235,0.10), rgba(37,99,235,0))',
        }}
      />
      {children}
    </AbsoluteFill>
  );
};
