import assert from 'node:assert/strict';
import test from 'node:test';
import {createFrameChunkPlan, getAacFrameAlignment} from './chunk-plan.mjs';

test('creates four contiguous chunks aligned to AAC frame boundaries', () => {
  const alignment = getAacFrameAlignment(30, 48000);
  const {framesPerChunk, chunks} = createFrameChunkPlan(
    154505,
    4,
    alignment,
  );

  assert.equal(alignment, 16);
  assert.equal(framesPerChunk, 38640);
  assert.deepEqual(
    chunks.map(({startFrame, endFrame}) => [startFrame, endFrame]),
    [
      [0, 38639],
      [38640, 77279],
      [77280, 115919],
      [115920, 154504],
    ],
  );
  assert.equal(chunks.reduce((sum, chunk) => sum + chunk.frameCount, 0), 154505);
});

test('preserves a short final chunk without gaps or overlaps', () => {
  const {chunks} = createFrameChunkPlan(33, 4);

  assert.deepEqual(
    chunks.map(({startFrame, endFrame}) => [startFrame, endFrame]),
    [
      [0, 8],
      [9, 17],
      [18, 26],
      [27, 32],
    ],
  );
});

test('rejects invalid chunk plans', () => {
  assert.throws(() => createFrameChunkPlan(0, 4), /composition frame count/);
  assert.throws(() => createFrameChunkPlan(3, 4), /chunk count/);
  assert.throws(() => createFrameChunkPlan(10, 2, 0), /frame alignment/);
});
