#!/usr/bin/env python3
"""Backfill script — calculate Tier 0 demand-driven scores for all existing videos.

This script is part of Phase 0 baseline building. It:
1. Ensures a default DemandProfile exists (auto-generates from CompanyProfile if needed)
2. Scores all existing videos against the active DemandProfile
3. Creates Recommendation records for videos that meet the threshold
4. Prints a summary report with A/B comparison samples

Usage:
    cd backend
    python -m scripts.backfill_demand_scores [--limit N] [--dry-run]

Or from project root:
    cd backend && python ../scripts/backfill_demand_scores.py [--limit N]
"""

import asyncio
import argparse
import logging
import sys
import os

# Add backend to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from app.database import AsyncSessionLocal, create_tables
from app.services import demand_profile_service, demand_scoring_service
from app.models.video import Video
from app.models.recommendation import Recommendation
from sqlalchemy import select, func

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)


async def main(limit: int = 500, dry_run: bool = False):
    """Main backfill routine."""
    logger.info("=" * 60)
    logger.info("Phase 0: Demand Score Backfill")
    logger.info("=" * 60)

    # Initialize tables (ensures new tables exist)
    await create_tables()
    logger.info("Database tables verified.")

    async with AsyncSessionLocal() as db:
        # Step 1: Ensure default DemandProfile
        logger.info("\n--- Step 1: Ensure DemandProfile ---")
        profile = await demand_profile_service.ensure_default_profile(db)
        await db.commit()
        logger.info(f"Active DemandProfile: '{profile.name}' (id={profile.id})")
        logger.info(f"  Goal type: {profile.goal_type}")
        logger.info(f"  Goal keywords: {profile.goal_keywords}")
        logger.info(f"  Conversion keywords: {profile.conversion_keywords}")

        # Step 2: Count existing videos
        count_result = await db.execute(select(func.count(Video.id)))
        total_videos = count_result.scalar() or 0
        logger.info(f"\n--- Step 2: Video inventory ---")
        logger.info(f"Total videos in database: {total_videos}")

        if total_videos == 0:
            logger.warning("No videos found. Nothing to backfill.")
            return

        # Step 3: Score videos
        actual_limit = min(limit, total_videos)
        logger.info(f"\n--- Step 3: Scoring {actual_limit} most recent videos ---")

        if dry_run:
            logger.info("[DRY RUN] Would score videos but not saving.")
            # Score a sample of 5 for preview
            result = await db.execute(
                select(Video).order_by(Video.created_at.desc()).limit(5)
            )
            sample_videos = list(result.scalars().all())
            for video in sample_videos:
                scoring = await demand_scoring_service.score_video_for_demand(db, video, profile)
                logger.info(f"  Video #{video.id}: '{(video.desc or '')[:40]}...'")
                logger.info(f"    Old viral_score: {video.viral_score}")
                logger.info(f"    New composite: {scoring['composite_score']} ({scoring['confidence']})")
                logger.info(f"    Reason: {scoring['reason']}")
            return

        batch_result = await demand_scoring_service.score_and_recommend_batch(
            db, profile, limit=actual_limit,
        )
        await db.commit()

        logger.info(f"  Scored: {batch_result['scored']}")
        logger.info(f"  Recommended (above threshold {profile.min_score_threshold}): {batch_result['recommended']}")
        logger.info(f"  Skipped: {batch_result['skipped']}")

        # Step 4: A/B comparison sample
        logger.info(f"\n--- Step 4: A/B Comparison Sample (top 10 divergences) ---")
        rec_result = await db.execute(
            select(Recommendation.video_id)
            .where(Recommendation.demand_profile_id == profile.id)
            .order_by(Recommendation.composite_score.desc())
            .limit(20)
        )
        sample_ids = [row[0] for row in rec_result.all()]

        if sample_ids:
            comparisons = await demand_scoring_service.ab_compare_scores(
                db, sample_ids[:10], profile,
            )
            logger.info(f"{'ID':>6} | {'Old':>5} | {'New':>5} | {'Delta':>6} | {'Confidence':>10} | Title")
            logger.info("-" * 80)
            for c in comparisons:
                logger.info(
                    f"{c['video_id']:>6} | {c['old_score']:>5.1f} | {c['new_composite_score']:>5.1f} | "
                    f"{c['score_delta']:>+6.1f} | {c['new_confidence']:>10} | {c['title'][:30]}"
                )

        # Step 5: Summary
        logger.info(f"\n--- Summary ---")
        rec_count_result = await db.execute(
            select(func.count(Recommendation.id))
            .where(Recommendation.demand_profile_id == profile.id)
        )
        total_recs = rec_count_result.scalar() or 0
        pending_result = await db.execute(
            select(func.count(Recommendation.id))
            .where(
                Recommendation.demand_profile_id == profile.id,
                Recommendation.status == "pending",
            )
        )
        pending_recs = pending_result.scalar() or 0
        logger.info(f"Total recommendations: {total_recs}")
        logger.info(f"Pending review: {pending_recs}")
        logger.info("Phase 0 backfill complete!")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Backfill demand-driven scores for existing videos")
    parser.add_argument("--limit", type=int, default=500, help="Max videos to score (default: 500)")
    parser.add_argument("--dry-run", action="store_true", help="Preview scoring without saving")
    args = parser.parse_args()

    asyncio.run(main(limit=args.limit, dry_run=args.dry_run))
