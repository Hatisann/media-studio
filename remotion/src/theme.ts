import {loadFont} from '@remotion/google-fonts/NotoSansJP';

export const FPS = 30;
export const WIDTH = 1920;
export const HEIGHT = 1080;

export const COLORS = {
  bgTop: '#f8fafc',
  bgBottom: '#edf2f7',
  panel: '#ffffff',
  accent: '#2563eb',
  text: '#172033',
  muted: '#64748b',
} as const;

const {fontFamily} = loadFont('normal', {
  weights: ['400', '700', '900'],
  subsets: ['japanese', 'latin'],
});

export const FONT_FAMILY = fontFamily;
