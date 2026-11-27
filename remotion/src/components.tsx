import React from 'react';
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
  const frameOpacity = interpolate(
    frame,
    [durationInFrames - 12, durationInFrames],
    [1, 0],
    clampOpts,
  );
  const glowX = Math.sin(frame / 90) * 60;

  return (
    <AbsoluteFill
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
