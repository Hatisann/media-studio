export const validateOutputStreams = ({
  streams,
  totalFrames,
  fps,
  width,
  height,
  sampleRate,
  chunkCount,
}) => {
  const video = streams.find(({codec_type}) => codec_type === 'video');
  const audio = streams.find(({codec_type}) => codec_type === 'audio');
  const videoFrames = Number(video?.nb_frames);
  const videoFrameRate = video?.avg_frame_rate?.split('/');
  const videoFps =
    videoFrameRate?.length === 2
      ? Number(videoFrameRate[0]) / Number(videoFrameRate[1])
      : Number.NaN;
  const audioDuration = Number(audio?.duration);
  const audioPaddingLimitSeconds = (chunkCount * 1024) / sampleRate;
  const expectedDuration = totalFrames / fps;

  if (
    video?.codec_name !== 'h264' ||
    video.width !== width ||
    video.height !== height ||
    videoFrames !== totalFrames ||
    !Number.isFinite(videoFps) ||
    Math.abs(videoFps - fps) > 0.01
  ) {
    throw new Error(
      `Combined video stream does not match the render plan: ${JSON.stringify(video)}`,
    );
  }

  if (
    audio?.codec_name !== 'aac' ||
    !Number.isFinite(audioDuration) ||
    Math.abs(audioDuration - expectedDuration) >
      audioPaddingLimitSeconds + 1 / sampleRate
  ) {
    throw new Error(
      `Combined audio stream duration is outside AAC padding tolerance: ${JSON.stringify(audio)}`,
    );
  }

  return {videoFrames, audioDuration, expectedDuration};
};
