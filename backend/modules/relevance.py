"""
InstaMate — Relevance Scoring Engine (FR-07, FR-08)
Scores a video for niche relevance on a 0-100 scale using
keyword matching on title + description + tags.

Strategy:
  1. Exact keyword matches → high base score
  2. Partial (substring) matches → medium score
  3. Bonus for title matches (title keywords matter more)
  4. Bonus for high engagement signals (view count, likes)
  5. Bonus for viral indicators in title ("how to", "viral", etc.)
  6. Penalty for off-topic blacklist words

No spaCy model download required — pure string matching is
fast, offline, and sufficient for keyword-based niche filtering.
The spaCy import is used only if the model is already installed.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional


# ── Blacklist terms that disqualify any niche ─────────────────────
_GLOBAL_BLACKLIST = {
    "watermarked", "advertisement", "sponsored", "ad only",
    "only fans", "18+", "nsfw", "explicit",
}

# ── Niche-specific negative terms ─────────────────────────────────
_NICHE_BLACKLIST: dict[str, set[str]] = {
    "fitness":       {"gaming", "mukbang", "asmr", "unboxing"},
    "food":          {"fitness", "workout", "gym", "crypto", "forex"},
    "easy_money":    {"gaming", "cooking", "recipe", "fitness", "workout"},
    "entertainment": set(),   # entertainment is broad
    "education":     {"gambling", "betting", "crypto pump"},
}

# ── Engagement-signal phrases that boost relevance ─────────────────
_VIRAL_SIGNALS = [
    "how to", "tutorial", "tips", "hack", "secret", "viral",
    "must see", "unbelievable", "shocking", "amazing", "best",
    "top 5", "top 10", "watch this", "you need to", "life changing",
    "day in my life", "transformation",
]


@dataclass
class VideoCandidate:
    """
    Intermediate object passed between crawler → scorer → downloader.
    All fields are optional so platforms that don't have them can leave None.
    """
    url:           str
    platform:      str
    title:         str         = ""
    description:   str         = ""
    tags:          list[str]   = field(default_factory=list)
    duration_sec:  Optional[int] = None
    view_count:    Optional[int] = None
    like_count:    Optional[int] = None
    author:        str         = ""
    niche_slug:    str         = ""
    relevance_score: int       = 0


class RelevanceScorer:
    """
    Scores a VideoCandidate against a niche's keyword set.
    Returns score in range [0, 100].
    Scores < 75 should be discarded (FR-08).
    """

    # FR-10: duration bounds
    MIN_DURATION_SEC = 10
    MAX_DURATION_SEC = 180  # 3 minutes

    def __init__(self, niche_slug: str, keywords: list[str]):
        self.niche_slug = niche_slug
        # Normalise keywords to lowercase for matching
        self.keywords = [k.lower().strip() for k in keywords if k.strip()]
        self.blacklist = _NICHE_BLACKLIST.get(niche_slug, set()) | _GLOBAL_BLACKLIST

    # ── Public API ────────────────────────────────────────────────
    def score(self, candidate: VideoCandidate) -> int:
        """
        Calculate and return the relevance score [0-100].
        Sets candidate.relevance_score in place.
        """
        score = self._calculate(candidate)
        candidate.relevance_score = score
        return score

    def passes_duration_filter(self, candidate: VideoCandidate) -> bool:
        """FR-10: discard too-short or too-long videos."""
        if candidate.duration_sec is None:
            return True  # unknown duration → allow, check at download
        return self.MIN_DURATION_SEC <= candidate.duration_sec <= self.MAX_DURATION_SEC

    # ── Internal scoring ──────────────────────────────────────────
    def _calculate(self, c: VideoCandidate) -> int:
        combined_text = self._combined_text(c)

        # 1. Blacklist check → hard 0
        if self._is_blacklisted(combined_text):
            return 0

        # 2. Duration filter → 0 if clearly out of bounds
        if c.duration_sec is not None:
            if not self.passes_duration_filter(c):
                return 0

        score = 0

        # 3. Keyword matching
        title_lower = c.title.lower()
        desc_lower  = (c.description or "").lower()
        tags_lower  = " ".join(t.lower() for t in (c.tags or []))

        for keyword in self.keywords:
            # Normalise multi-word keywords for flexible matching
            kw_parts = keyword.lower().split()

            in_title = self._keyword_in_text(kw_parts, title_lower)
            in_desc  = self._keyword_in_text(kw_parts, desc_lower)
            in_tags  = self._keyword_in_text(kw_parts, tags_lower)

            if in_title:
                score += 20   # title match is the most important signal
            elif in_desc:
                score += 9
            elif in_tags:
                score += 6

        # Cap keyword contribution at 70
        score = min(score, 70)

        # 4. Viral-signal bonus (max +15)
        viral_bonus = sum(
            4 for signal in _VIRAL_SIGNALS if signal in title_lower
        )
        score += min(viral_bonus, 15)

        # 5. Engagement bonus (max +15)
        engagement_bonus = self._engagement_bonus(c)
        score += min(engagement_bonus, 15)

        # 6. At least 1 keyword part must match title or desc for a non-zero score
        has_any_match = any(
            any(part in title_lower or part in desc_lower or part in tags_lower
                for part in kw.lower().split())
            for kw in self.keywords
        )
        if not has_any_match:
            return 0

        return min(score, 100)

    def _keyword_in_text(self, keyword_parts: list[str], text: str) -> bool:
        """
        Check if all parts of a multi-word keyword appear in text.
        'home workout' matches text containing both 'home' and 'workout'
        even if they're not adjacent.
        """
        return all(part in text for part in keyword_parts)

    def _combined_text(self, c: VideoCandidate) -> str:
        parts = [c.title, c.description or ""] + (c.tags or [])
        return " ".join(parts).lower()

    def _is_blacklisted(self, text: str) -> bool:
        return any(term in text for term in self.blacklist)

    def _engagement_bonus(self, c: VideoCandidate) -> int:
        bonus = 0
        if c.view_count:
            if c.view_count > 1_000_000:
                bonus += 10
            elif c.view_count > 100_000:
                bonus += 6
            elif c.view_count > 10_000:
                bonus += 3
        if c.like_count:
            if c.like_count > 50_000:
                bonus += 5
            elif c.like_count > 5_000:
                bonus += 3
        return bonus


def score_candidate(
    candidate: VideoCandidate,
    niche_slug: str,
    keywords: list[str],
) -> int:
    """Convenience one-liner for scoring a single candidate."""
    scorer = RelevanceScorer(niche_slug=niche_slug, keywords=keywords)
    return scorer.score(candidate)
