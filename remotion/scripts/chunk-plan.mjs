const gcd = (left, right) => {
  let a = left;
  let b = right;
  while (b !== 0) {
    [a, b] = [b, a % b];
  }
  return a;
};

export const getAacFrameAlignment = (fps, sampleRate = 48000) => {
  if (!Number.isFinite(fps) || fps <= 0) {
    throw new Error(`Invalid frame rate: ${fps}`);
  }
  if (!Number.isInteger(sampleRate) || sampleRate <= 0) {
    throw new Error(`Invalid audio sample rate: ${sampleRate}`);
  }

  const samplesPerVideoFrame = sampleRate / fps;
  if (!Number.isInteger(samplesPerVideoFrame)) {
    return 1;
  }

  return 1024 / gcd(1024, samplesPerVideoFrame);
};

export const createFrameChunkPlan = (
  totalFrames,
  chunkCount,
  frameAlignment = 1,
) => {
  if (!Number.isInteger(totalFrames) || totalFrames <= 0) {
    throw new Error(`Invalid composition frame count: ${totalFrames}`);
  }
  if (!Number.isInteger(chunkCount) || chunkCount <= 0 || chunkCount > totalFrames) {
    throw new Error(`Invalid chunk count: ${chunkCount}`);
  }
  if (!Number.isInteger(frameAlignment) || frameAlignment <= 0) {
    throw new Error(`Invalid frame alignment: ${frameAlignment}`);
  }

  const targetChunkSize = Math.ceil(totalFrames / chunkCount);
  const alignedChunkSize =
    Math.ceil(targetChunkSize / frameAlignment) * frameAlignment;
  const framesPerChunk =
    alignedChunkSize * (chunkCount - 1) < totalFrames
      ? alignedChunkSize
      : targetChunkSize;

  const chunks = Array.from({length: chunkCount}, (_, index) => {
    const startFrame = index * framesPerChunk;
    const endFrame = Math.min(
      totalFrames - 1,
      startFrame + framesPerChunk - 1,
    );

    return {
      index,
      startFrame,
      endFrame,
      frameCount: endFrame - startFrame + 1,
    };
  });

  if (chunks.some(({startFrame, endFrame}) => startFrame > endFrame)) {
    throw new Error('Chunk plan contains an empty range.');
  }

  return {framesPerChunk, chunks};
};
