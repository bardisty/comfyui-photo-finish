"""Write and read video a few frames at a time, so long or large clips never sit in RAM whole.

Frames are encoded the way ComfyUI's own Save Video encodes them (H.264 yuv420p, BT.709 tags,
AAC sound), so the files behave the same downstream.
"""
import math
from contextlib import suppress
from fractions import Fraction

import av
import numpy as np
import torch

from comfy_api.latest._input_impl import video_types as vt


def _with_samples(audio):
    wave = audio.get("waveform") if audio is not None else None
    return audio if wave is not None and wave.numel() else None


def aac_rate(rate):
    """Preserve supported sample rates, using 48 kHz for nonstandard inputs."""
    if rate <= 0:
        raise ValueError("The audio sample rate must be positive.")
    rates = av.codec.Codec("aac", "w").audio_rates
    return rate if not rates or rate in rates else 48000


class Writer:
    """MP4 writer: write(frames) takes float [T, H, W, 3] in 0..1; close() adds the sound and finishes."""

    def __init__(self, path, width, height, fps, crf=16, preset="medium", audio=None):
        self.out = av.open(path, mode="w", format="mp4", options={"movflags": "use_metadata_tags+faststart"})
        try:
            self._configure(width, height, fps, crf, preset, audio)
        except BaseException:
            with suppress(Exception):
                self.out.close()
            raise

    def _configure(self, width, height, fps, crf, preset, audio):
        self.rate = Fraction(round(float(fps) * 1000), 1000)
        self.video = self.out.add_stream("libx264", rate=self.rate)
        codec = self.video.codec_context
        codec.width, codec.height = width, height
        codec.pix_fmt = "yuv420p"
        codec.options = vt.video_encoder_options(vt.VideoCodec.H264, crf, preset, "yuv420p")
        vt.set_video_color_properties(codec, "sRGB")
        self.audio, self.audio_stream, self.frames = _with_samples(audio), None, 0
        if self.audio is not None:
            wave = audio["waveform"]
            layout = {1: "mono", 2: "stereo", 6: "5.1"}.get(wave.shape[1])
            if layout is None:
                # Component videos only supply a channel count, not speaker positions.
                self.audio = dict(audio, waveform=wave.float().mean(dim=1, keepdim=True))
                layout = "mono"
            self.layout = layout
            self.audio_stream = self.out.add_stream("aac", rate=aac_rate(int(audio["sample_rate"])), layout=layout)

    def write(self, frames):
        for f in frames:
            img = (f[..., :3] * 255).clamp(0, 255).byte().cpu().numpy()
            frame = av.VideoFrame.from_ndarray(img, format="rgb24").reformat(format="yuv420p", dst_colorspace=vt.BT709_NCL)
            vt.set_video_color_properties(frame, "sRGB")
            self.out.mux(self.video.encode(frame))
            self.frames += 1

    def close(self):
        self.out.mux(self.video.encode(None))
        if self.audio_stream is not None and self.frames:
            sr = int(self.audio["sample_rate"])
            wave = self.audio["waveform"][0, :, :math.ceil(sr / self.rate * self.frames)]
            frame = av.AudioFrame.from_ndarray(wave.float().cpu().contiguous().numpy(), format="fltp", layout=self.layout)
            frame.sample_rate, frame.pts = sr, 0
            rate = self.audio_stream.codec_context.sample_rate
            if sr != rate:
                resampler = av.AudioResampler(format="fltp", layout=self.layout, rate=rate)
                for chunk in resampler.resample(frame) + resampler.resample(None):
                    self.out.mux(self.audio_stream.encode(chunk))
            else:
                self.out.mux(self.audio_stream.encode(frame))
            self.out.mux(self.audio_stream.encode(None))
        self.out.close()


def _source(video):
    get = getattr(video, "get_stream_source", None)
    # VideoInput's fallback calls save_to, which would transcode the very
    # frames and samples we need to inspect. Only use a real stream override.
    base = getattr(vt, "VideoInput", None)
    default = getattr(base, "get_stream_source", None)
    if get is None or getattr(get, "__func__", get) is default:
        return None
    try:                                                  # ComfyUI decodes a trimmed or cropped video itself, which applies both
        start, duration = video.get_active_trim_window()
        if start or duration or video.get_active_crop_rect() is not None:
            return None
    except AttributeError:
        pass
    try:
        return get()
    except Exception:
        return None


def _orientation(frame):
    # Newer hosts also recognize mirrored display matrices.
    reader = getattr(vt, "_FrameOrientationReader", None)
    if reader is not None:
        return reader().read(frame)
    return round(getattr(frame, "rotation", 0) / 90) % 4, False


def even_size(width, height):
    """H.264 4:2:0 needs an even number of rows and columns."""
    return width + width % 2, height + height % 2


def pad_even(frames):
    # Repeat the edge instead of losing a row or column of the approved image.
    if frames.shape[1] % 2:
        frames = torch.cat((frames, frames[:, -1:]), dim=1)
    if frames.shape[2] % 2:
        frames = torch.cat((frames, frames[:, :, -1:]), dim=2)
    return frames


class Reader:
    """Resolve a clip once, even when the host needs to apply a crop or trim."""

    def __init__(self, video):
        self.source = _source(video)
        self.components = video.get_components() if self.source is None else None

    def _open(self):
        if hasattr(self.source, "seek"):
            self.source.seek(0)
        return av.open(self.source)

    def info(self):
        """Width, height, fps and frame count (zero when the file omits it)."""
        if self.components is not None:
            c = self.components
            if not c.images.shape[0]:
                raise ValueError("The video has no readable frames.")
            return c.images.shape[2], c.images.shape[1], float(c.frame_rate), c.images.shape[0]
        with self._open() as container:
            if not container.streams.video:
                raise ValueError("The video has no readable frames.")
            s = container.streams.video[0]
            decoded = container.decode(video=0)
            first = next(decoded, None)
            if first is None:
                raise ValueError("The video has no readable frames.")
            w, h = first.width, first.height
            if _orientation(first)[0] % 2:
                w, h = h, w
            rate = next((r for r in (s.average_rate, s.guessed_rate, s.base_rate) if r and r > 0), None)
            if rate is None:
                raise ValueError("The video has no usable frame rate.")
            return w, h, float(rate), s.frames

    def frames(self, batch=8):
        if self.components is not None:
            imgs = self.components.images
            for i in range(0, imgs.shape[0], batch):
                yield imgs[i:i + batch, ..., :3]
            return
        with self._open() as container:
            buf = []
            orientation = None
            for f in container.decode(video=0):
                if orientation is None:
                    orientation = _orientation(f)
                turns, mirrored = orientation
                img = f.to_ndarray(format="rgb24")
                if mirrored:
                    img = img[::-1]
                if turns or mirrored:
                    img = np.rot90(img, turns).copy()
                buf.append(torch.from_numpy(img))
                if len(buf) == batch:
                    yield torch.stack(buf).float() / 255
                    buf = []
            if buf:
                yield torch.stack(buf).float() / 255

    def audio(self):
        """{'waveform': [1, C, L], 'sample_rate'} or None."""
        if self.components is not None:
            return _with_samples(self.components.audio)
        with self._open() as container:
            # Match ComfyUI's VideoFromFile.save_to and skip tracks without
            # a decoder (for example, an additional spatial audio track).
            s = next((track for track in reversed(container.streams.audio) if track.codec_context is not None), None)
            if s is None:
                return None
            # Let FFmpeg normalize signed and unsigned PCM and unpack interleaved channels.
            sr = s.codec_context.sample_rate
            layout = s.codec_context.layout
            downmix = len(layout.channels) not in (1, 2, 6)
            if downmix:
                layout = "stereo"
            resampler = av.AudioResampler(format="fltp", layout=layout, rate=sr)
            chunks = []
            for f in container.decode(s):
                chunks.extend(frame.to_ndarray() for frame in resampler.resample(f))
            chunks.extend(frame.to_ndarray() for frame in resampler.resample(None))
            if not chunks:
                return None
            wave = torch.from_numpy(np.concatenate(chunks, axis=1))[None]
            if not wave.numel():
                return None
            if downmix:
                # Correlated channels can sum above full scale. Keep their relative levels.
                wave.div_(wave.abs().amax().clamp_min(1))
            return {"waveform": wave, "sample_rate": sr}
