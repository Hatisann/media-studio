import {combineChunks, getVideoMetadata, RenderInternals} from '@remotion/renderer';
import {mkdir, readFile, stat} from 'node:fs/promises';
import path from 'node:path';
import {createFrameChunkPlan} from './chunk-plan.mjs';
import {validateOutputStreams} from './validate-output-streams.mjs';

const chunkDirectory = path.resolve('out', 'chunks');
const firstMetadataPath = path.join(chunkDirectory, 'part-0.json');
const firstMetadata = JSON.parse(
  await readFile(firstMetadataPath, 'utf8'),
);
const {chunkCount, framesPerChunk, totalFrames, frameAlignment} =
  firstMetadata;

if (
  !Number.isInteger(chunkCount) ||
  chunkCount !== 4 ||
  !Number.isInteger(totalFrames) ||
  !Number.isInteger(framesPerChunk)
) {
  throw new Error('Chunk metadata is missing or invalid.');
}

const {chunks} = createFrameChunkPlan(
  totalFrames,
  chunkCount,
  frameAlignment,
);
const videoFiles = [];
const audioFiles = [];

for (const expected of chunks) {
  const metadataPath = path.join(
    chunkDirectory,
    `part-${expected.index}.json`,
  );
  const metadata = JSON.parse(await readFile(metadataPath, 'utf8'));
  if (
    metadata.chunkIndex !== expected.index ||
    metadata.chunkCount !== chunkCount ||
    metadata.startFrame !== expected.startFrame ||
    metadata.endFrame !== expected.endFrame ||
    metadata.frameCount !== expected.frameCount ||
    metadata.framesPerChunk !== framesPerChunk ||
    metadata.totalFrames !== totalFrames ||
    metadata.fps !== firstMetadata.fps ||
    metadata.width !== firstMetadata.width ||
    metadata.height !== firstMetadata.height ||
    metadata.sampleRate !== firstMetadata.sampleRate ||
    metadata.audioBitrate !== firstMetadata.audioBitrate
  ) {
    throw new Error(`Part ${expected.index} metadata does not match the render plan.`);
  }

  const videoPath = path.join(chunkDirectory, `part-${expected.index}.ts`);
  const audioPath = path.join(chunkDirectory, `part-${expected.index}.aac`);
  const [videoStats, audioStats] = await Promise.all([
    stat(videoPath),
    stat(audioPath),
  ]);
  if (videoStats.size === 0 || audioStats.size === 0) {
    throw new Error(`Part ${expected.index} is empty.`);
  }

  videoFiles.push(videoPath);
  audioFiles.push(audioPath);
}

const outputLocation = path.resolve('out', '微分-lecture.mp4');
await mkdir(path.dirname(outputLocation), {recursive: true});
console.log('Combining four H.264/AAC chunks with Remotion combineChunks().');

let lastReportedProgress = -5;
await combineChunks({
  videoFiles,
  audioFiles,
  outputLocation,
  codec: 'h264',
  audioCodec: 'aac',
  audioBitrate: firstMetadata.audioBitrate,
  preferLossless: false,
  fps: firstMetadata.fps,
  sampleRate: firstMetadata.sampleRate,
  framesPerChunk,
  compositionDurationInFrames: totalFrames,
  logLevel: 'info',
  onProgress: ({totalProgress}) => {
    const percentage = Math.floor(totalProgress * 100);
    if (percentage >= lastReportedProgress + 5 || percentage === 100) {
      console.log(`Combining chunks: ${percentage}%`);
      lastReportedProgress = percentage;
    }
  },
});

const [outputStats, outputMetadata] = await Promise.all([
  stat(outputLocation),
  getVideoMetadata(outputLocation),
]);
if (outputStats.size === 0) {
  throw new Error('The combined MP4 is empty.');
}
if (
  outputMetadata.width !== firstMetadata.width ||
  outputMetadata.height !== firstMetadata.height ||
  Math.abs(outputMetadata.fps - firstMetadata.fps) > 0.01 ||
  !outputMetadata.audioCodec ||
  !outputMetadata.canPlayInVideoTag ||
  !outputMetadata.supportsSeeking
) {
  throw new Error(
    `Combined MP4 validation failed: ${JSON.stringify(outputMetadata)}`,
  );
}

const {stdout} = await RenderInternals.callFf({
  args: [
    '-v',
    'error',
    '-show_entries',
    'stream=codec_type,codec_name,width,height,avg_frame_rate,duration,nb_frames',
    '-of',
    'json',
    outputLocation,
  ],
  bin: 'ffprobe',
  indent: false,
  logLevel: 'error',
  binariesDirectory: null,
  cancelSignal: undefined,
});
const streamMetadata = JSON.parse(stdout);
const verifiedStreams = validateOutputStreams({
  streams: streamMetadata.streams,
  totalFrames,
  fps: firstMetadata.fps,
  width: firstMetadata.width,
  height: firstMetadata.height,
  sampleRate: firstMetadata.sampleRate,
  chunkCount,
});

console.log(
  `Verified ${outputLocation}: ${outputMetadata.width}x${outputMetadata.height} at ${outputMetadata.fps}fps, ${verifiedStreams.videoFrames} video frames, and ${outputMetadata.audioCodec} audio.`,
);
