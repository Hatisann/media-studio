import React from 'react';
import {AbsoluteFill, interpolate, useCurrentFrame} from 'remotion';
import {COLORS, FONT_FAMILY} from './theme';

const clampOpts = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;

export const fadeIn = (frame: number, start: number, length = 18) =>
  interpolate(frame, [start, start + length], [0, 1], clampOpts);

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
