"""本地语音转文字。

默认使用 SenseVoice（sherpa-onnx，CPU）：中文短句准确率和速度都优于 Whisper small，
带标点与数字规整，不依赖 torch。可通过 ASR_ENGINE=whisper 切回 faster-whisper。

音频解码统一交给 PyAV，浏览器录制的 webm / m4a / ogg 都能直接处理，无需 ffmpeg。
模型首次使用时自动从 HF 镜像下载到 .hf-cache/sensevoice（约 240MB）。
"""
from __future__ import annotations

import logging
import re
import threading
from pathlib import Path

from src.core.config import settings

logger = logging.getLogger(__name__)

_engine = None
_engine_kind = ""
_engine_lock = threading.Lock()

_SENSEVOICE_REPO = "csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17"
_SENSEVOICE_FILES = ("model.int8.onnx", "tokens.txt")
_TAG_PATTERN = re.compile(r"<\|[^|]+\|>")


class AsrUnavailable(RuntimeError):
    """依赖未安装或模型加载失败。"""


def _sensevoice_dir() -> Path:
    if settings.asr_sensevoice_dir:
        return Path(settings.asr_sensevoice_dir)
    return settings.hf_cache_path / "sensevoice"


def _ensure_sensevoice_files() -> tuple[Path, Path]:
    directory = _sensevoice_dir()
    directory.mkdir(parents=True, exist_ok=True)
    try:
        from huggingface_hub import hf_hub_download
    except ImportError as exc:  # pragma: no cover
        raise AsrUnavailable("未安装 huggingface_hub，无法自动下载语音模型") from exc
    for name in _SENSEVOICE_FILES:
        target = directory / name
        if target.exists() and target.stat().st_size > 1024:
            continue
        logger.info("下载语音模型 %s", name)
        try:
            hf_hub_download(repo_id=_SENSEVOICE_REPO, filename=name, local_dir=str(directory))
        except Exception as exc:
            raise AsrUnavailable(f"语音模型下载失败：{exc}") from exc
    return directory / "model.int8.onnx", directory / "tokens.txt"


def _load_sensevoice():
    try:
        import sherpa_onnx
    except ImportError as exc:  # pragma: no cover - 依赖缺失时给出明确提示
        raise AsrUnavailable("未安装 sherpa-onnx，请执行 pip install sherpa-onnx") from exc
    model, tokens = _ensure_sensevoice_files()
    logger.info("加载 SenseVoice 模型 %s", model)
    try:
        return sherpa_onnx.OfflineRecognizer.from_sense_voice(
            model=str(model),
            tokens=str(tokens),
            num_threads=settings.asr_num_threads,
            use_itn=True,
            language=settings.asr_language or "zh",
        )
    except Exception as exc:
        raise AsrUnavailable(f"语音模型加载失败：{exc}") from exc


def _load_whisper():
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:  # pragma: no cover
        raise AsrUnavailable("未安装 faster-whisper，请执行 pip install faster-whisper") from exc
    logger.info(
        "加载 Whisper 模型 %s（device=%s, compute_type=%s）",
        settings.asr_model,
        settings.asr_device,
        settings.asr_compute_type,
    )
    try:
        return WhisperModel(
            settings.asr_model,
            device=settings.asr_device,
            compute_type=settings.asr_compute_type,
        )
    except Exception as exc:
        raise AsrUnavailable(f"语音模型加载失败：{exc}") from exc


def _ensure_engine():
    global _engine, _engine_kind
    if _engine is not None:
        return _engine_kind, _engine
    with _engine_lock:
        if _engine is None:
            if str(settings.asr_engine).lower() == "whisper":
                _engine = _load_whisper()
                _engine_kind = "whisper"
            else:
                _engine = _load_sensevoice()
                _engine_kind = "sensevoice"
    return _engine_kind, _engine


def _decode_audio(path: str):
    """把任意容器格式解码成 16k 单声道 float32。"""
    import av
    import numpy as np

    container = av.open(path)
    try:
        stream = container.streams.audio[0]
        resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
        chunks = []
        for frame in container.decode(stream):
            for item in resampler.resample(frame):
                chunks.append(item.to_ndarray().reshape(-1))
        for item in resampler.resample(None):
            chunks.append(item.to_ndarray().reshape(-1))
    finally:
        container.close()
    if not chunks:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate(chunks).astype(np.float32) / 32768.0


def transcribe(path: str) -> str:
    """把音频文件转成纯文本，没有有效语音时返回空字符串。"""
    kind, engine = _ensure_engine()
    if kind == "sensevoice":
        samples = _decode_audio(path)
        if samples.size == 0:
            return ""
        import numpy as np

        if float(np.sqrt(np.mean(samples * samples))) < 0.002:
            # 纯静音时模型容易输出“没。”之类的幻觉，直接按无语音处理
            return ""
        stream = engine.create_stream()
        stream.accept_waveform(16000, samples)
        engine.decode_stream(stream)
        return _TAG_PATTERN.sub("", stream.result.text or "").strip()

    segments, _info = engine.transcribe(
        path,
        language=settings.asr_language or None,
        vad_filter=True,
        beam_size=5,
        condition_on_previous_text=False,
        initial_prompt=settings.asr_initial_prompt or None,
    )
    return "".join(segment.text for segment in segments).strip()
