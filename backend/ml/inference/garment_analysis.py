"""One-call photo analysis used when a user uploads a clothing photo:
category (V4 classifier), colour name, pattern ("busy"), formality and a
ready-to-use item name, so the user does not have to type any of it."""
from __future__ import annotations

from pathlib import Path

import numpy as np

from typing import Sequence

from inference.garment_classifier import (
    FORMALITY_NAMES,
    busy_score,
    formality_level,
    predict_probabilities,
)
from inference.stylista_recommender import color_name

REVIEW_CONFIDENCE = 0.55  # ask the user to confirm below this...
REVIEW_MARGIN = 0.20  # ...or when the runner-up is this close
CLIP_WEIGHT = 0.6  # measured on real product photos: CLIP+V4 beats either alone
NEIGHBOUR_SIMILARITY = 0.88  # "this looks like an item you already labelled"


def _hex_to_rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def analyse_photo(
    image_path: Path,
    cutout_path: Path | None = None,
    *,
    available_categories: Sequence[str] | None = None,
    reference_items: Sequence[tuple[np.ndarray, str]] = (),
) -> dict:
    """reference_items: (CLIP embedding, category) of the user's existing items,
    so corrections the user made earlier improve later uploads."""
    from inference.garment_classifier import (
        CLASS_TO_CATEGORY,
        MENS_CATEGORIES,
        WOMENS_CATEGORIES,
        best_noun,
        clip_category_probabilities,
    )

    classes, probs = predict_probabilities([image_path])
    model_probs: dict[str, float] = {}
    for name, p in zip(classes, probs[0]):
        category = CLASS_TO_CATEGORY[name][0]
        model_probs[category] = model_probs.get(category, 0.0) + float(p)

    embedding = None
    text_embedder = None
    try:
        from inference.clip_inference import extract_clip_embeddings, extract_text_embeddings

        embedding = extract_clip_embeddings([image_path])[0]
        text_embedder = extract_text_embeddings
    except Exception:  # CLIP is optional; fall back to the V4 classifier alone
        embedding = None

    names = list(available_categories or sorted(set(model_probs)))
    combined = {name: model_probs.get(name, 0.0) for name in names}
    if embedding is not None and text_embedder is not None:
        clip_probs = clip_category_probabilities(embedding, names, text_embedder)
        if clip_probs:
            combined = {
                name: CLIP_WEIGHT * clip_probs.get(name, 0.0)
                + (1 - CLIP_WEIGHT) * model_probs.get(name, 0.0)
                for name in names
            }
        # Personal memory: a near-duplicate of an item the user already has.
        best_sim, best_cat = 0.0, None
        for ref_embedding, ref_category in reference_items:
            sim = float(np.dot(embedding, ref_embedding))
            if sim > best_sim and ref_category in combined:
                best_sim, best_cat = sim, ref_category
        if best_cat is not None and best_sim >= NEIGHBOUR_SIMILARITY:
            combined = {name: 0.5 * value for name, value in combined.items()}
            combined[best_cat] += 0.5

    # Wardrobe-based prior: a wardrobe of kurtis and dresses makes a men's kurta
    # much less likely (and vice versa).
    owned = [category for _, category in reference_items]
    womens = sum(category in WOMENS_CATEGORIES for category in owned)
    mens = sum(category in MENS_CATEGORIES for category in owned)
    if womens >= 2 and womens > 3 * mens:
        combined = {n: v * (0.3 if n in MENS_CATEGORIES else 1.0) for n, v in combined.items()}
    elif mens >= 2 and mens > 3 * womens:
        combined = {n: v * (0.3 if n in WOMENS_CATEGORIES else 1.0) for n, v in combined.items()}

    total = sum(combined.values()) or 1.0
    ranked = sorted(((n, v / total) for n, v in combined.items()), key=lambda kv: kv[1], reverse=True)
    category_name, category_confidence = ranked[0]
    if category_name == "Dupatta" and "Hijab" in combined and cutout_path is not None:
        # A scarf with an enclosed face opening is a hijab photographed on a head.
        try:
            from PIL import Image

            from inference.outfit_composer import has_face_opening, remove_small_blobs

            with Image.open(cutout_path) as cut:
                if has_face_opening(remove_small_blobs(cut)):
                    ranked = [("Hijab", max(category_confidence, 0.7))] + [
                        kv for kv in ranked if kv[0] != "Hijab"
                    ]
                    category_name, category_confidence = ranked[0]
        except Exception:
            pass
    runner_up = ranked[1][1] if len(ranked) > 1 else 0.0

    # Fine label (keeps gender / bottom type) from the V4 classes of that category.
    inside = [(n, float(p)) for n, p in zip(classes, probs[0]) if CLASS_TO_CATEGORY[n][0] == category_name]
    if inside:
        model_label, model_confidence = max(inside, key=lambda kv: kv[1])
        noun = CLASS_TO_CATEGORY[model_label][1]
    else:  # categories the V4 model has no class for (e.g. Kameez, Shalwar Kameez)
        model_label, model_confidence = "", 0.0
        noun = category_name.lower()

    if embedding is not None and text_embedder is not None:
        noun = best_noun(embedding, category_name, text_embedder) or noun

    from inference.color_inference import extract_dominant_color_records

    color = extract_dominant_color_records([image_path], cutout_paths=[cutout_path])[0]
    color_hex = str(color["color_1_hex"])
    friendly_color = color_name(_hex_to_rgb(color_hex))
    formality = formality_level(model_label, embedding, text_embedder)

    return {
        "model_label": model_label,
        "model_confidence": model_confidence,
        "category_name": category_name,
        "category_confidence": category_confidence,
        "alternatives": ranked[:3],
        "needs_review": category_confidence < REVIEW_CONFIDENCE
        or (category_confidence - runner_up) < REVIEW_MARGIN,
        "color_hex": color_hex,
        "color_name": friendly_color,
        "busy": busy_score(image_path, cutout_path),
        "formality": FORMALITY_NAMES[formality],
        "item_name": f"{friendly_color.capitalize()} {noun}",
        "embedding": embedding if embedding is not None else np.zeros(0),
    }
