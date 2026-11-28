import base64
import io
import json
import os
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image

from app.database import DATA_DIR

MODELS_DIR = DATA_DIR / "models"
HF_CACHE_DIR = MODELS_DIR / "huggingface"
PADDLE_CACHE_DIR = MODELS_DIR / "paddleocr"
VISION_CONFIG_PATH = DATA_DIR / "vision_config.json"

for _d in (MODELS_DIR, HF_CACHE_DIR, PADDLE_CACHE_DIR):
    _d.mkdir(parents=True, exist_ok=True)

# Keep large model caches on D:\ drive instead of C:\Users\...\ .cache
os.environ.setdefault("HF_HOME", str(HF_CACHE_DIR))
os.environ.setdefault("PADDLEX_HOME", str(PADDLE_CACHE_DIR))
os.environ.setdefault("PADDLE_PDX_CACHE_HOME", str(PADDLE_CACHE_DIR))
os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")
os.environ.setdefault("FLAGS_use_mkldnn", "0")

DEFAULT_VISION_CONFIG = {
    "mode": "auto",  # auto | local_hf | ollama | api | paddle_only
    "hf_model_id": "Qwen/Qwen3-VL-2B-Instruct",
    "ollama_url": "http://127.0.0.1:11434",
    "ollama_model": "qwen3-vl:2b",
    "api_base_url": "",
    "api_key": "",
    "api_model": "Qwen/Qwen3-VL-8B-Instruct",
    "enable_qwen_for_samples": True,
    "enable_qwen_for_assignments": True,
}

_PADDLE_OCR = None
_QWEN_MODEL = None
_QWEN_PROCESSOR = None
_QWEN_MODEL_ID_LOADED = None


def load_vision_config() -> dict:
    if VISION_CONFIG_PATH.exists():
        try:
            saved = json.loads(VISION_CONFIG_PATH.read_text(encoding="utf-8"))
            cfg = dict(DEFAULT_VISION_CONFIG)
            cfg.update(saved)
            return cfg
        except Exception:
            pass
    return dict(DEFAULT_VISION_CONFIG)


def save_vision_config(patch: dict) -> dict:
    cfg = load_vision_config()
    for k, v in patch.items():
        if k in DEFAULT_VISION_CONFIG and v is not None:
            cfg[k] = v
    VISION_CONFIG_PATH.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    return cfg


def is_local_qwen_cached(model_id: str = "Qwen/Qwen3-VL-2B-Instruct") -> bool:
    slug = "models--" + model_id.replace("/", "--")
    snap_dir = HF_CACHE_DIR / "hub" / slug / "snapshots"
    if not snap_dir.exists():
        return False
    return any(snap_dir.iterdir())


def _check_ollama_qwen(ollama_url: str) -> Optional[str]:
    try:
        req = urllib.request.Request(f"{ollama_url.rstrip('/')}/api/tags", method="GET")
        with urllib.request.urlopen(req, timeout=1.5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            models = [m.get("name", "") for m in data.get("models", [])]
            for m in models:
                if "qwen3-vl" in m.lower() or "qwen2.5vl" in m.lower():
                    return m
    except Exception:
        pass
    return None


def get_vision_status() -> dict:
    cfg = load_vision_config()
    paddle_ready = True
    try:
        import paddleocr  # noqa: F401
    except Exception:
        paddle_ready = False

    torch_available = False
    cuda_available = False
    gpu_name = None
    try:
        import torch
        torch_available = True
        cuda_available = bool(torch.cuda.is_available())
        if cuda_available:
            gpu_name = torch.cuda.get_device_name(0)
    except Exception:
        pass

    hf_cached = is_local_qwen_cached(cfg["hf_model_id"])
    ollama_model = _check_ollama_qwen(cfg["ollama_url"])
    api_configured = bool(cfg.get("api_base_url") and cfg.get("api_key"))

    active_backend = "paddle_only"
    if cfg["mode"] != "paddle_only":
        if cfg["mode"] == "api" and api_configured:
            active_backend = f"api ({cfg['api_model']})"
        elif cfg["mode"] == "ollama" and ollama_model:
            active_backend = f"ollama ({ollama_model})"
        elif cfg["mode"] == "local_hf" and torch_available and hf_cached:
            active_backend = f"local_hf ({cfg['hf_model_id']})"
        elif cfg["mode"] == "auto":
            if api_configured:
                active_backend = f"api ({cfg['api_model']})"
            elif ollama_model:
                active_backend = f"ollama ({ollama_model})"
            elif torch_available and hf_cached:
                active_backend = f"local_hf ({cfg['hf_model_id']})"

    # Redact api_key in status payload
    safe_cfg = dict(cfg)
    if safe_cfg.get("api_key"):
        k = safe_cfg["api_key"]
        safe_cfg["api_key"] = (k[:4] + "..." + k[-4:]) if len(k) > 10 else "****"

    return {
        "opencv_ready": True,
        "paddleocr_ready": paddle_ready,
        "torch_available": torch_available,
        "cuda_available": cuda_available,
        "gpu_name": gpu_name,
        "qwen_hf_cached": hf_cached,
        "ollama_qwen_model": ollama_model,
        "api_configured": api_configured,
        "active_qwen_backend": active_backend,
        "models_dir": str(MODELS_DIR),
        "config": safe_cfg,
    }


def get_paddle_ocr():
    global _PADDLE_OCR
    if _PADDLE_OCR is None:
        from paddleocr import PaddleOCR
        _PADDLE_OCR = PaddleOCR(
            use_doc_orientation_classify=False,
            use_doc_unwarping=False,
            use_textline_orientation=True,
            lang="en",
            enable_mkldnn=False,
        )
    return _PADDLE_OCR


def preprocess_for_vision(image_bgr: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """
    OpenCV preprocessing for maximum OCR & VLM accuracy:
      1. Resize excessively huge images while keeping text crisp (max side 2400px)
      2. Illumination normalization (removes camera shadows / uneven flash)
      3. CLAHE local contrast boost on grayscale
    Returns: (enhanced_bgr, norm_gray)
    """
    h, w = image_bgr.shape[:2]
    if max(h, w) > 2400:
        scale = 2400.0 / max(h, w)
        image_bgr = cv2.resize(image_bgr, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)

    gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
    k_size = max(31, (min(gray.shape[:2]) // 24) | 1)
    kernel_bg = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k_size, k_size))
    bg = cv2.morphologyEx(gray, cv2.MORPH_CLOSE, kernel_bg)
    bg = cv2.GaussianBlur(bg, (15, 15), 0)
    bg = np.maximum(bg, 20)
    norm_gray = np.clip((gray.astype(np.float32) / bg.astype(np.float32)) * 255.0, 0, 255).astype(np.uint8)

    clahe = cv2.createCLAHE(clipLimit=1.8, tileGridSize=(8, 8))
    norm_enhanced = clahe.apply(norm_gray)
    enhanced_bgr = cv2.cvtColor(norm_enhanced, cv2.COLOR_GRAY2BGR)
    return enhanced_bgr, norm_gray


def run_paddle_ocr(image_bgr: np.ndarray) -> List[Dict[str, Any]]:
    """
    Run PaddleOCR 3.x (.predict) and return standardized detections:
      [{"box": [[x,y],...], "text": str, "score": float}, ...]
    sorted top-to-bottom, left-to-right.
    """
    ocr = get_paddle_ocr()
    results = ocr.predict(image_bgr)
    detections: List[Dict[str, Any]] = []

    for res in results:
        data = None
        if hasattr(res, "json") and isinstance(res.json, dict):
            data = res.json.get("res", res.json)
        elif isinstance(res, dict):
            data = res.get("res", res)

        if isinstance(data, dict):
            texts = data.get("rec_texts", []) or []
            scores = data.get("rec_scores", []) or []
            polys = data.get("dt_polys", []) or data.get("rec_polys", []) or []
            for idx, txt in enumerate(texts):
                t_clean = str(txt).strip()
                if not t_clean:
                    continue
                score = float(scores[idx]) if idx < len(scores) else 0.9
                box = polys[idx] if idx < len(polys) else [[0, 0], [10, 0], [10, 10], [0, 10]]
                if hasattr(box, "tolist"):
                    box = box.tolist()
                detections.append({"box": box, "text": t_clean, "score": score})

    # Sort top-to-bottom, then left-to-right
    detections.sort(
        key=lambda d: (
            min(pt[1] for pt in d["box"]),
            min(pt[0] for pt in d["box"]),
        )
    )
    return detections


def _image_to_base64_png(image_bgr: np.ndarray, max_side: int = 1400) -> str:
    h, w = image_bgr.shape[:2]
    if max(h, w) > max_side:
        scale = max_side / max(h, w)
        image_bgr = cv2.resize(image_bgr, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
    rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
    buf = io.BytesIO()
    Image.fromarray(rgb).save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii")


def _load_local_qwen_model(model_id: str):
    global _QWEN_MODEL, _QWEN_PROCESSOR, _QWEN_MODEL_ID_LOADED
    if _QWEN_MODEL is not None and _QWEN_MODEL_ID_LOADED == model_id:
        return _QWEN_MODEL, _QWEN_PROCESSOR

    import torch
    from transformers import AutoProcessor, Qwen3VLForConditionalGeneration

    load_kwargs: Dict[str, Any] = {
        "cache_dir": str(HF_CACHE_DIR),
    }
    if torch.cuda.is_available():
        load_kwargs["device_map"] = "auto"
        load_kwargs["torch_dtype"] = torch.float16
        # Use 4-bit quantization if bitsandbytes is installed on 4GB VRAM GPUs
        try:
            import bitsandbytes  # noqa: F401
            from transformers import BitsAndBytesConfig
            load_kwargs["quantization_config"] = BitsAndBytesConfig(load_in_4bit=True)
        except Exception:
            pass
    else:
        load_kwargs["torch_dtype"] = torch.float32

    _QWEN_PROCESSOR = AutoProcessor.from_pretrained(model_id, cache_dir=str(HF_CACHE_DIR))
    _QWEN_MODEL = Qwen3VLForConditionalGeneration.from_pretrained(model_id, **load_kwargs)
    _QWEN_MODEL_ID_LOADED = model_id
    return _QWEN_MODEL, _QWEN_PROCESSOR


def download_local_qwen_model(model_id: Optional[str] = None) -> dict:
    """Explicitly download & cache Qwen3-VL locally onto D:\\HandWriteAI\\backend\\data\\models."""
    cfg = load_vision_config()
    mid = model_id or cfg["hf_model_id"]
    _load_local_qwen_model(mid)
    return {"downloaded": True, "model_id": mid, "cache_dir": str(HF_CACHE_DIR)}


def _call_qwen3_vl(image_bgr: np.ndarray, prompt: str, max_tokens: int = 1600) -> Tuple[Optional[str], str]:
    """
    Dispatch image + prompt to the active Qwen3-VL backend (API, Ollama, or Local HuggingFace).
    Returns (response_text_or_None, backend_label).
    """
    cfg = load_vision_config()
    mode = cfg.get("mode", "auto")
    if mode == "paddle_only":
        return None, "paddle_only"

    b64_png = _image_to_base64_png(image_bgr, max_side=1400)

    # 1. OpenAI-Compatible Qwen3-VL API (DashScope / OpenRouter / vLLM / SiliconFlow)
    api_ready = bool(cfg.get("api_base_url") and cfg.get("api_key"))
    if mode == "api" or (mode == "auto" and api_ready):
        if api_ready:
            try:
                from openai import OpenAI
                client = OpenAI(base_url=cfg["api_base_url"], api_key=cfg["api_key"])
                resp = client.chat.completions.create(
                    model=cfg["api_model"],
                    messages=[
                        {
                            "role": "user",
                            "content": [
                                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64_png}"}},
                                {"type": "text", "text": prompt},
                            ],
                        }
                    ],
                    max_tokens=max_tokens,
                    temperature=0.1,
                )
                txt = (resp.choices[0].message.content or "").strip()
                if txt:
                    return txt, f"Qwen3-VL API ({cfg['api_model']})"
            except Exception:
                if mode == "api":
                    return None, "api_error"

    # 2. Local Ollama Qwen3-VL
    ollama_tag = _check_ollama_qwen(cfg.get("ollama_url", "http://127.0.0.1:11434"))
    if mode == "ollama" or (mode == "auto" and ollama_tag):
        target_tag = ollama_tag or cfg.get("ollama_model", "qwen3-vl:2b")
        try:
            payload = json.dumps(
                {
                    "model": target_tag,
                    "messages": [{"role": "user", "content": prompt, "images": [b64_png]}],
                    "stream": False,
                    "options": {"temperature": 0.1, "num_predict": max_tokens},
                }
            ).encode("utf-8")
            req = urllib.request.Request(
                f"{cfg['ollama_url'].rstrip('/')}/api/chat",
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=90) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                txt = (data.get("message", {}).get("content") or "").strip()
                if txt:
                    return txt, f"Qwen3-VL Ollama ({target_tag})"
        except Exception:
            if mode == "ollama":
                return None, "ollama_error"

    # 3. Local HuggingFace Qwen/Qwen3-VL-2B-Instruct (runs if cached or explicitly forced)
    mid = cfg.get("hf_model_id", "Qwen/Qwen3-VL-2B-Instruct")
    if mode == "local_hf" or (mode == "auto" and is_local_qwen_cached(mid)):
        try:
            from qwen_vl_utils import process_vision_info

            model, processor = _load_local_qwen_model(mid)
            data_url = f"data:image/png;base64,{b64_png}"
            messages = [
                {
                    "role": "user",
                    "content": [
                        {"type": "image", "image": data_url},
                        {"type": "text", "text": prompt},
                    ],
                }
            ]
            text_prompt = processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
            image_inputs, video_inputs = process_vision_info(messages)
            inputs = processor(
                text=[text_prompt],
                images=image_inputs,
                videos=video_inputs,
                padding=True,
                return_tensors="pt",
            ).to(model.device)
            generated_ids = model.generate(**inputs, max_new_tokens=max_tokens)
            trimmed = [out_ids[len(in_ids):] for in_ids, out_ids in zip(inputs.input_ids, generated_ids)]
            out_text = processor.batch_decode(trimmed, skip_special_tokens=True)[0].strip()
            if out_text:
                return out_text, f"Qwen3-VL Local ({mid})"
        except Exception:
            pass

    return None, "paddle_only"


def refine_sample_lines_with_qwen(
    image_bgr: np.ndarray,
    paddle_detections: List[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], str]:
    """
    Use Qwen3-VL to verify/correct handwritten line transcriptions detected by PaddleOCR
    so character segmentation maps glyphs to the exact right letters.
    """
    cfg = load_vision_config()
    if not paddle_detections or not cfg.get("enable_qwen_for_samples", True):
        return paddle_detections, "OpenCV + PaddleOCR"

    draft_lines = "\n".join(f"{i+1}. {d['text']}" for i, d in enumerate(paddle_detections))
    prompt = (
        "You are transcribing handwritten sample lines for font extraction. "
        "Here are preliminary OCR readings numbered 1..N:\n"
        f"{draft_lines}\n\n"
        "Look closely at the handwritten image and return the EXACT corrected transcription for each numbered line "
        "in the exact format `1. <text>` (keep casing, digits, and punctuation exact). Return ONLY the numbered lines."
    )
    qwen_out, backend = _call_qwen3_vl(image_bgr, prompt, max_tokens=1200)
    if not qwen_out:
        return paddle_detections, "OpenCV + PaddleOCR"

    updated = [dict(d) for d in paddle_detections]
    for raw_ln in qwen_out.splitlines():
        raw_ln = raw_ln.strip()
        if "." not in raw_ln:
            continue
        prefix, rest = raw_ln.split(".", 1)
        if prefix.strip().isdigit():
            idx = int(prefix.strip()) - 1
            cleaned = rest.strip()
            if 0 <= idx < len(updated) and cleaned:
                updated[idx]["text"] = cleaned
                updated[idx]["score"] = max(updated[idx]["score"], 0.96)

    return updated, f"OpenCV + PaddleOCR + {backend}"


def extract_perfect_text_hybrid(image_bgr: np.ndarray) -> Tuple[str, str]:
    """
    Full hybrid OpenCV + PaddleOCR + Qwen3-VL pipeline for assignment images & scanned PDFs.
    Returns: (structured_text, engine_label)
    """
    enhanced_bgr, _ = preprocess_for_vision(image_bgr)
    detections = run_paddle_ocr(enhanced_bgr)

    # Group PaddleOCR boxes into horizontal visual lines
    lines: List[str] = []
    current_line: List[Tuple[float, str]] = []
    last_mid_y = None
    last_h = 20.0

    for det in detections:
        box, txt = det["box"], det["text"]
        ys = [pt[1] for pt in box]
        xs = [pt[0] for pt in box]
        y0, y1, x0 = min(ys), max(ys), min(xs)
        mid_y = (y0 + y1) * 0.5
        h = max(10.0, y1 - y0)
        if last_mid_y is None or abs(mid_y - last_mid_y) <= max(last_h, h) * 0.55:
            current_line.append((x0, txt))
            last_mid_y = mid_y if last_mid_y is None else (last_mid_y + mid_y) * 0.5
            last_h = max(last_h, h)
        else:
            current_line.sort(key=lambda t: t[0])
            lines.append(" ".join(t[1] for t in current_line))
            current_line = [(x0, txt)]
            last_mid_y = mid_y
            last_h = h

    if current_line:
        current_line.sort(key=lambda t: t[0])
        lines.append(" ".join(t[1] for t in current_line))

    paddle_text = "\n".join(lines)

    cfg = load_vision_config()
    if not cfg.get("enable_qwen_for_assignments", True):
        return paddle_text, "OpenCV + PaddleOCR"

    prompt = (
        "Convert the text in this image into clean, 100% accurate, spell-checked assignment text. "
        "Use PaddleOCR's draft below as a layout guide, fix any OCR typos, preserve math symbols/equations, "
        "and apply lightweight semantic tags:\n"
        "- Prefix main titles with `# `\n"
        "- Prefix section headers or numbered questions (`Q1.`, `1.`) with `## ` if appropriate\n"
        "- Wrap key definitions or bold important terms with `**...**`\n"
        "- Wrap highlighted notes or examples with `==...==`\n"
        "- Use `- ` for bullet items\n\n"
        f"PaddleOCR draft:\n{paddle_text or '(no text detected by OCR — read image directly)'}\n\n"
        "Output ONLY the clean formatted text with no extra commentary."
    )
    qwen_text, backend = _call_qwen3_vl(enhanced_bgr, prompt, max_tokens=2000)
    if qwen_text:
        return qwen_text, f"OpenCV + PaddleOCR + {backend}"

    return paddle_text, "OpenCV + PaddleOCR"
