import {bundle} from '@remotion/bundler';
import {renderMedia, selectComposition} from '@remotion/renderer';
import {mkdir, readFile, stat, writeFile} from 'node:fs/promises';
import path from 'node:path';
import {createFrameChunkPlan, getAacFrameAlignment} from './chunk-plan.mjs';

const compositionId = 'DifferentialLecture';
const chunkCount = Number(process.env.CHUNK_COUNT);
const chunkIndex = Number(process.env.CHUNK_INDEX);
const sampleRate = 48000;
const audioBitrate = '320k';
const remotionRoot = process.cwd();
const propsPath = path.resolve(
  remotionRoot,
  '..',
  'textbooks',
  'processed',
  '微分',
  'スキャン_20261126-2130',
  'lecture.json',
);

if (
  !Number.isInteger(chunkCount) ||
  !Number.isInteger(chunkIndex) ||
  chunkIndex < 0 ||
  chunkIndex >= chunkCount
) {
  throw new Error(
    `Invalid chunk configuration: index=${process.env.CHUNK_INDEX}, count=${process.env.CHUNK_COUNT}`,
  );
}

const inputProps = JSON.parse(await readFile(propsPath, 'utf8'));
const serveUrl = await bundle({
  entryPoint: path.resolve(remotionRoot, 'src', 'index.ts'),
});
const composition = await selectComposition({
  serveUrl,
  id: compositionId,
  inputProps,
  logLevel: 'info',
});

const fps = composition.fps;
const durationInFrames = composition.durationInFrames;
const frameAlignment = getAacFrameAlignment(fps, sampleRate);
const {framesPerChunk, chunks} = createFrameChunkPlan(
  durationInFrames,
  chunkCount,
  frameAlignment,
);
const chunk = chunks[chunkIndex];
const outputDirectory = path.resolve(remotionRoot, 'out', 'chunks');
const videoPath = path.join(outputDirectory, `part-${chunkIndex}.ts`);
const audioPath = path.join(outputDirectory, `part-${chunkIndex}.aac`);
const metadataPath = path.join(outputDirectory, `part-${chunkIndex}.json`);

await mkdir(outputDirectory, {recursive: true});
console.log(
  `Rendering part ${chunkIndex + 1}/${chunkCount}, frames ${chunk.startFrame}-${chunk.endFrame} (${chunk.frameCount} frames)`,
);

let lastReportedProgress = -5;
await renderMedia({
  composition,
  serveUrl,
  inputProps,
  outputLocation: videoPath,
  codec: 'h264-ts',
  audioCodec: 'aac',
  audioBitrate,
  separateAudioTo: audioPath,
  forSeamlessAacConcatenation: true,
  enforceAudioTrack: true,
  sampleRate,
  frameRange: [chunk.startFrame, chunk.endFrame],
  compositionStart: 0,
  concurrency: 1,
  disallowParallelEncoding: true,
  overwrite: true,
  logLevel: 'info',
  onProgress: ({progress, stitchStage}) => {
    const percentage = Math.floor(progress * 100);
    if (percentage >= lastReportedProgress + 5 || percentage === 100) {
      console.log(
        `Part ${chunkIndex + 1}/${chunkCount}: ${percentage}% (${stitchStage})`,
      );
      lastReportedProgress = percentage;
    }
  },
});

const [videoStats, audioStats] = await Promise.all([
  stat(videoPath),
  stat(audioPath),
]);
if (videoStats.size === 0 || audioStats.size === 0) {
  throw new Error(`Part ${chunkIndex + 1} produced an empty media file.`);
}

await writeFile(
  metadataPath,
  JSON.stringify(
    {
      chunkIndex,
      chunkCount,
      startFrame: chunk.startFrame,
      endFrame: chunk.endFrame,
      frameCount: chunk.frameCount,
      framesPerChunk,
      totalFrames: durationInFrames,
      fps,
      width: composition.width,
      height: composition.height,
      frameAlignment,
      sampleRate,
      audioBitrate,
    },
    null,
    2,
  ),
);
console.log(`Part ${chunkIndex + 1}/${chunkCount} saved and ready for checkpoint.`);
