"""Stylista V4 unified garment classifier (MobileNetV2, 38 classes).

23 Western classes (DeepFashion) + 15 desi classes (IndoFashion), trained with
"pad to square (white) -> 224x224" preprocessing and ImageNet normalisation.
Reported test accuracy 79.5% over all 38 fine classes (desi 89.4%, western
71.0%). Many western errors are between near-identical classes (men's vs
women's jeans), so predictions are also summed per app category, which is what
the app actually needs.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Sequence

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

import os

_MODELS = Path(__file__).resolve().parents[1] / "models"
# V5 (EfficientNet-B0, 81.0% test acc) when present, otherwise V4 (MobileNetV2, 79.5%).
_CANDIDATES = [
    _MODELS / "STYLISTA_V5" / "stylista_v5_best.pth",
    _MODELS / "STYLISTA_V4_UNIFIED" / "stylista_unified_best.pth",
]
MODEL_PATH = Path(os.getenv("STYLISTA_GARMENT_MODEL") or next((p for p in _CANDIDATES if p.is_file()), _CANDIDATES[-1]))
MODEL_DIR = MODEL_PATH.parent
INPUT_SIZE = 224


class GarmentClassifierError(RuntimeError):
    pass


# model class -> (app category name, everyday noun used in the item name)
CLASS_TO_CATEGORY: dict[str, tuple[str, str]] = {
    "MEN-Denim": ("Bottoms", "jeans"),
    "MEN-Jackets_Vests": ("Outerwear", "jacket"),
    "MEN-Pants": ("Bottoms", "trousers"),
    "MEN-Shirts_Polos": ("Tops", "shirt"),
    "MEN-Shorts": ("Bottoms", "shorts"),
    "MEN-Suiting": ("Suit", "suit"),
    "MEN-Sweaters": ("Tops", "sweater"),
    "MEN-Sweatshirts_Hoodies": ("Tops", "hoodie"),
    "MEN-Tees_Tanks": ("Tops", "t-shirt"),
    "WOMEN-Blouses_Shirts": ("Tops", "blouse"),
    "WOMEN-Cardigans": ("Outerwear", "cardigan"),
    "WOMEN-Denim": ("Bottoms", "jeans"),
    "WOMEN-Dresses": ("Dresses", "dress"),
    "WOMEN-Graphic_Tees": ("Tops", "graphic tee"),
    "WOMEN-Jackets_Coats": ("Outerwear", "jacket"),
    "WOMEN-Leggings": ("Bottoms", "leggings"),
    "WOMEN-Pants": ("Bottoms", "trousers"),
    "WOMEN-Rompers_Jumpsuits": ("Dresses", "jumpsuit"),
    "WOMEN-Shorts": ("Bottoms", "shorts"),
    "WOMEN-Skirts": ("Bottoms", "skirt"),
    "WOMEN-Sweaters": ("Tops", "sweater"),
    "WOMEN-Sweatshirts_Hoodies": ("Tops", "hoodie"),
    "WOMEN-Tees_Tanks": ("Tops", "top"),
    "blouse": ("Saree Blouse", "blouse"),
    "dhoti_pants": ("Bottoms", "dhoti pants"),
    "dupattas": ("Dupatta", "dupatta"),
    "gowns": ("Gown", "gown"),
    "kurta_men": ("Kurta (Men)", "kurta"),
    "leggings_and_salwars": ("Shalwar", "shalwar"),
    "lehenga": ("Lehenga", "lehenga"),
    "mojaris_men": ("Khussa", "khussa"),
    "mojaris_women": ("Khussa", "khussa"),
    "nehru_jackets": ("Waistcoat", "waistcoat"),
    "palazzos": ("Palazzo", "palazzo"),
    "petticoats": ("Petticoat", "petticoat"),
    "saree": ("Saree", "saree"),
    "sherwanis": ("Sherwani", "sherwani"),
    "women_kurta": ("Kurti", "kurti"),
}

# Categories the classifier can produce that older databases may not have yet.
# Categories recognised with CLIP prompts only (no V4 class).
CLIP_ONLY_CATEGORIES = ("Hijab",)
MODEL_CATEGORIES = sorted(
    {category for category, _ in CLASS_TO_CATEGORY.values()} | set(CLIP_ONLY_CATEGORIES)
)

# Lower / upper formality bounds per class (0 casual, 1 semi-formal, 2 festive, 3 bridal).
FORMALITY_BOUNDS: dict[str, tuple[int, int]] = {
    "sherwanis": (2, 3), "lehenga": (2, 3), "saree": (1, 3), "gowns": (1, 3),
    "MEN-Suiting": (1, 2), "nehru_jackets": (1, 2), "blouse": (1, 3),
    "MEN-Tees_Tanks": (0, 0), "WOMEN-Tees_Tanks": (0, 1), "WOMEN-Graphic_Tees": (0, 0),
    "MEN-Sweatshirts_Hoodies": (0, 0), "WOMEN-Sweatshirts_Hoodies": (0, 0),
    "MEN-Shorts": (0, 0), "WOMEN-Shorts": (0, 0), "MEN-Denim": (0, 1), "WOMEN-Denim": (0, 1),
    "WOMEN-Leggings": (0, 1), "petticoats": (1, 2),
    "WOMEN-Blouses_Shirts": (0, 2), "MEN-Shirts_Polos": (0, 1), "women_kurta": (0, 2),
}
FORMALITY_NAMES = ["casual", "semi-formal", "festive", "bridal"]
FORMALITY_PROMPTS = [
    "a photo of casual everyday clothing",
    "a photo of smart semi-formal clothing",
    "a photo of festive embellished clothing for Eid",
    "a photo of heavily embellished bridal wedding clothing",
]


@lru_cache(maxsize=1)
def _load():
    try:
        import torch
        from torchvision import models as tv_models
    except ImportError as exc:
        raise GarmentClassifierError(
            "torchvision is missing: run pip install torchvision"
        ) from exc
    if not MODEL_PATH.is_file():
        raise GarmentClassifierError(f"Model file is missing: {MODEL_PATH}")
    checkpoint = torch.load(MODEL_PATH, map_location="cpu", weights_only=False)
    classes = list(checkpoint["classes"])
    arch = checkpoint.get("arch", "mobilenet_v2")
    if arch not in ("mobilenet_v2", "efficientnet_b0"):
        raise GarmentClassifierError(f"Unsupported model architecture: {arch}")
    model = getattr(tv_models, arch)(weights=None, num_classes=len(classes))
    model.load_state_dict(checkpoint["model_state_dict"])
    model.eval()
    mean = np.asarray(checkpoint.get("mean", [0.485, 0.456, 0.406]), dtype=np.float32)
    std = np.asarray(checkpoint.get("std", [0.229, 0.224, 0.225]), dtype=np.float32)
    unknown = [name for name in classes if name not in CLASS_TO_CATEGORY]
    if unknown:
        raise GarmentClassifierError(f"No category mapping for classes: {unknown}")
    return model, classes, mean, std


def pad_to_square(image: Image.Image, fill=(255, 255, 255)) -> Image.Image:
    """Training preprocessing: pad the shorter side with white, keep the garment whole."""
    image = ImageOps.exif_transpose(image).convert("RGB")
    width, height = image.size
    side = max(width, height)
    canvas = Image.new("RGB", (side, side), fill)
    canvas.paste(image, ((side - width) // 2, (side - height) // 2))
    return canvas.resize((INPUT_SIZE, INPUT_SIZE), Image.BILINEAR)


def _tensor(paths: Sequence[Path]):
    import torch

    _, _, mean, std = _load()
    batch = []
    for path in paths:
        try:
            with Image.open(path) as source:
                array = np.asarray(pad_to_square(source), dtype=np.float32) / 255.0
        except (OSError, UnidentifiedImageError) as exc:
            raise GarmentClassifierError(f"Unreadable image: {path}") from exc
        batch.append(((array - mean) / std).transpose(2, 0, 1))
    return torch.from_numpy(np.stack(batch))


def predict_probabilities(paths: Sequence[Path]) -> tuple[list[str], np.ndarray]:
    import torch

    model, classes, _, _ = _load()
    with torch.no_grad():
        batch = _tensor(paths)
        # Flip test-time augmentation, as in the training notebook's evaluation.
        probs = 0.5 * (torch.softmax(model(batch), dim=1) + torch.softmax(model(torch.flip(batch, dims=[3])), dim=1))
        probs = probs.cpu().numpy()
    return classes, probs


@dataclass
class GarmentPrediction:
    model_label: str
    model_confidence: float
    category_name: str
    category_confidence: float
    category_alternatives: list[tuple[str, float]]
    noun: str


def summarise(classes: Sequence[str], probs: np.ndarray) -> GarmentPrediction:
    """Best fine class plus probabilities summed per app category."""
    per_category: dict[str, float] = {}
    for name, p in zip(classes, probs):
        category = CLASS_TO_CATEGORY[name][0]
        per_category[category] = per_category.get(category, 0.0) + float(p)
    ranked = sorted(per_category.items(), key=lambda kv: kv[1], reverse=True)
    best_category = ranked[0][0]
    # most likely fine class inside the chosen category (keeps gender / bottom type)
    inside = [(n, float(p)) for n, p in zip(classes, probs) if CLASS_TO_CATEGORY[n][0] == best_category]
    label, confidence = max(inside, key=lambda kv: kv[1])
    return GarmentPrediction(
        model_label=label,
        model_confidence=confidence,
        category_name=best_category,
        category_confidence=ranked[0][1],
        category_alternatives=ranked[:3],
        noun=CLASS_TO_CATEGORY[label][1],
    )


def classify(paths: Sequence[Path]) -> list[GarmentPrediction]:
    if not paths:
        return []
    classes, probs = predict_probabilities(paths)
    return [summarise(classes, row) for row in probs]


# ---------------------------------------------------------------------------
# Pattern ("busy") and formality, used by the outfit recommender
# ---------------------------------------------------------------------------
def busy_score(image_path: Path, cutout_path: Path | None = None) -> float:
    """0 = plain, 1 = heavily printed/embroidered. Edge density + colour spread on
    the garment pixels (cutout alpha when available)."""
    source = cutout_path if cutout_path is not None and cutout_path.is_file() else image_path
    with Image.open(source) as image:
        image = image.convert("RGBA").resize((160, 160))
        rgba = np.asarray(image, dtype=np.float32) / 255.0
    mask = rgba[..., 3] > 0.5
    if mask.sum() < 200:
        mask = np.ones(mask.shape, dtype=bool)
    gray = rgba[..., :3] @ np.asarray([0.299, 0.587, 0.114], dtype=np.float32)
    gy, gx = np.gradient(gray)
    magnitude = np.hypot(gx, gy)
    inner = mask.copy()
    inner[1:-1, 1:-1] &= mask[:-2, 1:-1] & mask[2:, 1:-1] & mask[1:-1, :-2] & mask[1:-1, 2:]
    edges = float((magnitude[inner] > 0.08).mean()) if inner.any() else 0.0
    spread = float(np.std(rgba[..., :3][mask], axis=0).mean())
    raw = 0.6 * np.clip((edges - 0.03) / 0.22, 0, 1) + 0.4 * np.clip((spread - 0.05) / 0.2, 0, 1)
    # Calibrated on real wardrobe photos: plain kurtis/tops ~0.3-0.55 raw,
    # denim ~0.6, block prints / embroidery 0.75+.
    return float(np.clip((raw - 0.3) / 0.6, 0, 1))


def formality_level(model_label: str, image_embedding: np.ndarray | None, text_embedder=None) -> int:
    low, high = FORMALITY_BOUNDS.get(model_label, (0, 2))
    guess = low
    if image_embedding is not None and text_embedder is not None:
        text = text_embedder(FORMALITY_PROMPTS)
        scores = 100.0 * (text @ (image_embedding / max(float(np.linalg.norm(image_embedding)), 1e-12)))
        probs = np.exp(scores - scores.max())
        probs /= probs.sum()
        # Expected level, rounded down: only clearly dressy pieces become festive.
        guess = int(np.floor(float(np.dot(probs, np.arange(len(probs)))) + 0.15))
    return int(np.clip(guess, low, high))


# ---------------------------------------------------------------------------
# CLIP zero-shot prompts per app category. The V4 classifier was trained on
# photos of people wearing clothes; on product / hanger / flat-lay photos CLIP is
# more robust, so the two are blended (see garment_analysis.py).
# ---------------------------------------------------------------------------
CATEGORY_PROMPTS: dict[str, list[str]] = {
    "Tops": ["a t-shirt", "a button-up shirt", "a western blouse", "a knit sweater", "a hoodie", "a crop top"],
    "Bottoms": ["blue denim jeans", "black denim jeans", "wide leg denim jeans", "tailored trousers", "a skirt", "shorts", "leggings"],
    "Dresses": ["a western dress", "a jumpsuit"],
    "Outerwear": ["a jacket", "a coat", "a cardigan"],
    "Kurti": ["a kurti, a long Pakistani tunic top", "a kameez, a long South Asian tunic", "a printed lawn kurta for women"],
    "Kameez": ["a kameez, a long South Asian tunic"],
    "Shalwar": ["a shalwar, loose gathered cotton South Asian trousers", "churidar pants"],
    "Dupatta": ["a long flat dupatta stole laid out", "a long embroidered dupatta"],
    "Hijab": ["a hijab headscarf wrapped around a head", "a hijab worn on a mannequin head"],
    "Shalwar Kameez": ["a full shalwar kameez suit with matching trousers"],
    "Kurta (Men)": ["a men's kurta"],
    "Lehenga": ["a lehenga skirt"],
    "Saree": ["a saree"],
    "Saree Blouse": ["a short cropped saree blouse, a choli"],
    "Gown": ["an anarkali gown", "a long flowing gown"],
    "Sherwani": ["a sherwani"],
    "Khussa": ["khussa shoes, embroidered flat shoes"],
    "Shoes": ["sneakers", "shoes", "heels"],
    "Waistcoat": ["a waistcoat"],
    "Palazzo": ["palazzo pants"],
    "Petticoat": ["a petticoat"],
    "Suit": ["a men's suit"],
    "Bags": ["a handbag", "a bag"],
    "Accessories": ["jewellery", "a watch", "sunglasses"],
}


def clip_category_probabilities(
    image_embedding: np.ndarray,
    category_names: Sequence[str],
    text_embedder,
) -> dict[str, float]:
    names = [name for name in category_names if name in CATEGORY_PROMPTS]
    if not names:
        return {}
    vectors = []
    for name in names:
        prompts = [f"a product photo of {text}, clothing" for text in CATEGORY_PROMPTS[name]]
        mean = np.asarray(text_embedder(prompts)).mean(axis=0)
        vectors.append(mean / max(float(np.linalg.norm(mean)), 1e-12))
    query = image_embedding / max(float(np.linalg.norm(image_embedding)), 1e-12)
    logits = 100.0 * np.stack(vectors) @ query
    logits -= logits.max()
    probs = np.exp(logits) / np.exp(logits).sum()
    return {name: float(p) for name, p in zip(names, probs)}


PROMPT_NOUNS: dict[str, str] = {
    "a t-shirt": "t-shirt", "a button-up shirt": "shirt", "a western blouse": "blouse",
    "a knit sweater": "sweater", "a hoodie": "hoodie", "a crop top": "crop top",
    "blue denim jeans": "jeans", "black denim jeans": "jeans", "wide leg denim jeans": "wide-leg jeans",
    "tailored trousers": "trousers", "a skirt": "skirt", "shorts": "shorts", "leggings": "leggings",
    "a western dress": "dress", "a jumpsuit": "jumpsuit", "a jacket": "jacket", "a coat": "coat",
    "a cardigan": "cardigan", "a kurti, a long Pakistani tunic top": "kurti",
    "a kameez, a long South Asian tunic": "kameez", "a printed lawn kurta for women": "kurti",
    "a shalwar, loose gathered cotton South Asian trousers": "shalwar", "churidar pants": "churidar",
    "a long flat dupatta stole laid out": "dupatta", "a long embroidered dupatta": "dupatta",
    "a hijab headscarf wrapped around a head": "hijab", "a hijab worn on a mannequin head": "hijab",
    "sneakers": "sneakers", "shoes": "shoes", "heels": "heels", "a handbag": "handbag", "a bag": "bag",
}
MENS_CATEGORIES = frozenset({"Kurta (Men)", "Sherwani", "Suit", "Waistcoat"})
WOMENS_CATEGORIES = frozenset({"Kurti", "Kameez", "Dresses", "Saree", "Lehenga", "Gown", "Dupatta",
                               "Saree Blouse", "Palazzo", "Shalwar Kameez"})


def best_noun(image_embedding: np.ndarray, category_name: str, text_embedder) -> str | None:
    """Most fitting everyday noun inside a category (e.g. 'jeans' vs 'skirt')."""
    prompts = [p for p in CATEGORY_PROMPTS.get(category_name, []) if p in PROMPT_NOUNS]
    if len(prompts) < 2:
        return PROMPT_NOUNS.get(prompts[0]) if prompts else None
    text = np.asarray(text_embedder([f"a product photo of {p}, clothing" for p in prompts]))
    scores = text @ (image_embedding / max(float(np.linalg.norm(image_embedding)), 1e-12))
    return PROMPT_NOUNS[prompts[int(np.argmax(scores))]]
