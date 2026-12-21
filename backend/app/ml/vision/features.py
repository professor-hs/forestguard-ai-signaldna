"""Image validation, quality assessment and embedding extraction.

Default embedding: handcrafted colour/texture/edge descriptor (no downloads required).
Optional: IMAGE_BACKBONE=resnet18 uses a pretrained torchvision ResNet-18 (ImageNet weights, downloaded on first use).
"""
import os
import cv2
import numpy as np
from PIL import Image, UnidentifiedImageError

SIZE = 224
_resnet = None


class InvalidImage(Exception):
    pass


def _handcrafted(img_bgr: np.ndarray) -> np.ndarray:
    hsv = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2HSV)
    hist = cv2.calcHist([hsv], [0, 1, 2], None, [8, 3, 3], [0, 180, 0, 256, 0, 256]).flatten()
    hist /= hist.sum() + 1e-9
    g = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    gx = cv2.Sobel(g, cv2.CV_32F, 1, 0); gy = cv2.Sobel(g, cv2.CV_32F, 0, 1)
    mag, ang = cv2.cartToPolar(gx, gy)
    oh, _ = np.histogram(ang, bins=12, range=(0, 2 * np.pi), weights=mag)
    oh = oh / (oh.sum() + 1e-9)
    # local binary-style texture histogram
    c = g[1:-1, 1:-1]
    code = np.zeros_like(c, dtype=np.uint8)
    for k, (dy, dx) in enumerate([(-1, -1), (-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1)]):
        nb = g[1 + dy:g.shape[0] - 1 + dy, 1 + dx:g.shape[1] - 1 + dx]
        code |= ((nb >= c).astype(np.uint8) << k)
    lbp, _ = np.histogram(code, bins=16, range=(0, 256))
    lbp = lbp / (lbp.sum() + 1e-9)
    mom = np.concatenate([img_bgr.reshape(-1, 3).mean(0) / 255, img_bgr.reshape(-1, 3).std(0) / 255])
    tiny = cv2.resize(g, (6, 6)).flatten() / 255.0
    return np.concatenate([hist, oh, lbp, mom, tiny]).astype(float)


def _resnet_embed(img_bgr: np.ndarray):
    global _resnet
    import torch, torchvision
    if _resnet is None:
        m = torchvision.models.resnet18(weights=torchvision.models.ResNet18_Weights.DEFAULT)
        m.fc = torch.nn.Identity(); m.eval(); _resnet = m
    rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
    rgb = (rgb - np.array([0.485, 0.456, 0.406])) / np.array([0.229, 0.224, 0.225])
    t = torch.from_numpy(rgb.transpose(2, 0, 1)).float().unsqueeze(0)
    with torch.no_grad():
        return _resnet(t)[0].numpy().astype(float)


def extract(path: str) -> dict:
    try:
        with Image.open(path) as im:
            im.verify()
        pil = Image.open(path).convert("RGB")
    except (UnidentifiedImageError, OSError, SyntaxError) as e:
        raise InvalidImage(f"Invalid image: {e}")
    w, h = pil.size
    if w < 32 or h < 32:
        raise InvalidImage("Image too small (<32px)")
    img = cv2.cvtColor(np.array(pil.resize((SIZE, SIZE))), cv2.COLOR_RGB2BGR)
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    blur = float(cv2.Laplacian(g, cv2.CV_64F).var())
    bright = float(g.mean())
    # obstruction proxy: fraction of the frame that is near-black/near-white or textureless
    edges = cv2.Canny(g, 50, 150)
    tile = edges.reshape(14, 16, 14, 16).mean((1, 3))
    textureless = float(np.mean(tile < 0.01))
    clipped = float(np.mean((g < 10) | (g > 245)))
    obstruction = float(np.clip(0.6 * textureless + 0.4 * clipped, 0, 1))
    issues = []
    if blur < 60: issues.append("blurred")
    if bright < 40: issues.append("too_dark")
    if bright > 220: issues.append("overexposed")
    if obstruction > 0.6: issues.append("possible_obstruction")
    if min(w, h) < 224: issues.append("low_resolution")
    qscore = float(np.clip(1 - 0.4 * (blur < 60) - 0.2 * (bright < 40 or bright > 220) - 0.4 * obstruction, 0, 1))
    backbone = "handcrafted-visual-v1"
    vec = None
    if os.getenv("IMAGE_BACKBONE", "").lower() == "resnet18":
        try:
            vec = _resnet_embed(img); backbone = "resnet18-imagenet"
        except Exception:
            vec = None
    if vec is None:
        vec = _handcrafted(img)
    insufficient = bool(blur < 60 or obstruction > 0.6 or qscore < 0.35)
    insufficient_reason = None
    if insufficient:
        insufficient_reason = "INSUFFICIENT VISUAL EVIDENCE: " + ", ".join(issues or ["low visual quality"]) + ". Do not infer exact species, age, sex, or weight from partial/blurred views."
    return {"vector": np.nan_to_num(vec).tolist(),
            "quality": {"width": w, "height": h, "blur_laplacian_var": blur, "brightness": bright,
                        "obstruction_score": obstruction, "issues": issues, "quality_score": qscore,
                        "insufficient_visual_evidence": insufficient, "insufficient_reason": insufficient_reason},
            "config": {"resize": SIZE, "backbone": backbone}}
