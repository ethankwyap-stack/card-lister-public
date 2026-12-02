#!/usr/bin/env python3
"""Find the one card being held up in a photo and cut it out, straightened.

the user films by flipping through a stack, so every frame shows several
overlapping cards. The one that matters is the big one near the middle.
"""
import cv2
import numpy as np

CARD_W, CARD_H = 735, 1026   # 3x a real card at 245x342: the video is 4K, and
                            # OCR needs the printed name and number legible.
ASPECT = CARD_W / CARD_H
ASPECT_TOL = 0.18                  # printing, tilt and crop all shift this
MIN_AREA_FRAC = 0.05               # ignore specks and far-away cards


def _order(pts):
    """Corners going round the card, starting at the one that leads a SHORT edge.

    cv2.boxPoints gives corners in order but with no idea which side is the
    card's short side. If we start on a long edge the warp lays the card on its
    side and squashes it, which is exactly what happened first time round.
    """
    a = np.linalg.norm(pts[0] - pts[1])
    b = np.linalg.norm(pts[1] - pts[2])
    if a > b:                       # first edge is the long one, so shift along
        pts = np.roll(pts, -1, axis=0)
    return pts.astype("float32")


def find_card(bgr):
    """Return the straightened card image, or None if no card is convincing."""
    h, w = bgr.shape[:2]
    small = cv2.resize(bgr, (w // 4, h // 4))
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    gray = cv2.bilateralFilter(gray, 9, 60, 60)
    edges = cv2.Canny(gray, 30, 110)
    edges = cv2.dilate(edges, np.ones((3, 3), np.uint8), iterations=2)

    contours, _ = cv2.findContours(edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    frame_area = small.shape[0] * small.shape[1]
    centre = np.array([small.shape[1] / 2, small.shape[0] / 2])

    best, best_score = None, 0.0
    for c in contours:
        area = cv2.contourArea(c)
        if area < frame_area * MIN_AREA_FRAC:
            continue
        # minAreaRect, not approxPolyDP: overlapping cards rarely give a clean
        # 4-corner outline, but a best-fit rotated rectangle always works.
        rect = cv2.minAreaRect(c)
        (rw, rh) = rect[1]
        if rw == 0 or rh == 0:
            continue
        width, height = min(rw, rh), max(rw, rh)
        if abs(width / height - ASPECT) > ASPECT_TOL:
            continue
        if area < 0.55 * rw * rh:          # contour must actually fill the box
            continue
        pts = _order(cv2.boxPoints(rect).astype("float32"))
        # Prefer big cards near the middle: that is the one being shown.
        offset = np.linalg.norm(pts.mean(axis=0) - centre) / np.linalg.norm(centre)
        score = (area / frame_area) * (1.0 - 0.6 * min(offset, 1.0))
        if score > best_score:
            best, best_score = pts * 4, score      # scale back to full size

    if best is None:
        return None
    dst = np.array([[0, 0], [CARD_W - 1, 0], [CARD_W - 1, CARD_H - 1],
                    [0, CARD_H - 1]], dtype="float32")
    return cv2.warpPerspective(bgr, cv2.getPerspectiveTransform(best, dst),
                               (CARD_W, CARD_H))
