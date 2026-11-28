import assert from 'node:assert/strict';
import test from 'node:test';
import {validateOutputStreams} from './validate-output-streams.mjs';

const expected = {
  totalFrames: 154505,
  fps: 30,
  width: 1920,
  height: 1080,
  sampleRate: 48000,
  chunkCount: 4,
};

const validStreams = (videoFrames = '154505', audioDuration = '5150.208') => [
  {
    codec_type: 'video',
    codec_name: 'h264',
    width: 1920,
    height: 1080,
    avg_frame_rate: '30/1',
    nb_frames: videoFrames,
  },
  {codec_type: 'audio', codec_name: 'aac', duration: audioDuration},
];

test('validates exact video frames while allowing AAC packet padding', () => {
  const result = validateOutputStreams({
    ...expected,
    streams: validStreams(),
  });

  assert.equal(result.videoFrames, expected.totalFrames);
});

test('allows AAC padding accumulated across independently rendered chunks', () => {
  const result = validateOutputStreams({
    ...expected,
    totalFrames: 400373,
    streams: validStreams('400373', '13345.813'),
  });

  assert.equal(result.audioDuration, 13345.813);
});

test('rejects video streams with missing or extra frames', () => {
  assert.throws(
    () =>
      validateOutputStreams({
        ...expected,
        streams: validStreams('154506'),
      }),
    /video stream does not match/,
  );
});

test('rejects audio duration beyond AAC packet padding', () => {
  assert.throws(
    () =>
      validateOutputStreams({
        ...expected,
        streams: validStreams('154505', '5150.3'),
      }),
    /audio stream duration is outside/,
  );
});
