"""DemandProfile service — CRUD operations, template import, auto-generation from CompanyProfile.

Handles:
  - List / get / create / update / delete demand profiles
  - Activate / deactivate (ensure only one active at a time)
  - Import from marketplace template JSON files
  - Auto-generate default profile from active CompanyProfile
  - List available marketplace templates
"""

import json
import logging
import os
from datetime import datetime
from typing import Optional, List, Dict, Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.demand_profile import DemandProfile
from app.models.company_profile import CompanyProfile

logger = logging.getLogger(__name__)

# Path to template JSON files
_TEMPLATES_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "..", "data", "demand_templates")


# ═══════════════════════════════════════════════════════════════════════════
# Template marketplace
# ═══════════════════════════════════════════════════════════════════════════

def list_marketplace_templates() -> List[Dict[str, Any]]:
    """Return all available marketplace template definitions."""
    templates = []
    templates_dir = os.path.normpath(_TEMPLATES_DIR)

    if not os.path.isdir(templates_dir):
        logger.warning(f"Templates directory not found: {templates_dir}")
        return templates

    for filename in sorted(os.listdir(templates_dir)):
        if not filename.endswith(".json"):
            continue
        filepath = os.path.join(templates_dir, filename)
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                data = json.load(f)
            data["template_id"] = filename.replace(".json", "")
            templates.append(data)
        except Exception as e:
            logger.error(f"Failed to load template {filename}: {e}")

    return templates


def get_marketplace_template(template_id: str) -> Optional[Dict[str, Any]]:
    """Load a single marketplace template by ID."""
    filepath = os.path.join(os.path.normpath(_TEMPLATES_DIR), f"{template_id}.json")
    if not os.path.isfile(filepath):
        return None
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
        data["template_id"] = template_id
        return data
    except Exception as e:
        logger.error(f"Failed to load template {template_id}: {e}")
        return None


# ═══════════════════════════════════════════════════════════════════════════
# CRUD
# ═══════════════════════════════════════════════════════════════════════════

async def list_profiles(db: AsyncSession) -> List[DemandProfile]:
    """List all demand profiles ordered by is_active desc, updated_at desc."""
    result = await db.execute(
        select(DemandProfile).order_by(
            DemandProfile.is_active.desc(),
            DemandProfile.updated_at.desc(),
        )
    )
    return list(result.scalars().all())


async def get_profile(db: AsyncSession, profile_id: int) -> Optional[DemandProfile]:
    """Get a single demand profile by ID."""
    result = await db.execute(
        select(DemandProfile).where(DemandProfile.id == profile_id)
    )
    return result.scalar_one_or_none()


async def get_active_profile(db: AsyncSession) -> Optional[DemandProfile]:
    """Get the currently active demand profile."""
    result = await db.execute(
        select(DemandProfile).where(DemandProfile.is_active == True)  # noqa: E712
    )
    return result.scalar_one_or_none()


async def create_profile(db: AsyncSession, data: Dict[str, Any]) -> DemandProfile:
    """Create a new demand profile from a dict of fields."""
    # Serialize list fields to JSON strings
    for field in ["goal_keywords", "negative_keywords", "conversion_keywords",
                   "preferred_content_types", "competitor_author_ids", "usage_hint_templates",
                   "target_content_types"]:
        if field in data and isinstance(data[field], list):
            data[field] = json.dumps(data[field], ensure_ascii=False)

    profile = DemandProfile(**data)
    db.add(profile)
    await db.flush()
    await db.refresh(profile)

    # If this is marked active, deactivate others
    if profile.is_active:
        await _deactivate_others(db, profile.id)

    return profile


async def update_profile(db: AsyncSession, profile_id: int, data: Dict[str, Any]) -> Optional[DemandProfile]:
    """Update an existing demand profile."""
    profile = await get_profile(db, profile_id)
    if not profile:
        return None

    # Serialize list fields to JSON strings
    for field in ["goal_keywords", "negative_keywords", "conversion_keywords",
                   "preferred_content_types", "competitor_author_ids", "usage_hint_templates",
                   "target_content_types"]:
        if field in data and isinstance(data[field], list):
            data[field] = json.dumps(data[field], ensure_ascii=False)

    for key, value in data.items():
        if hasattr(profile, key):
            setattr(profile, key, value)

    profile.updated_at = datetime.utcnow()

    # If setting active, deactivate others
    if data.get("is_active"):
        await _deactivate_others(db, profile.id)

    # If weights were manually changed, reset learning drift
    weight_fields = ["w_viral_potential", "w_conversion_signal", "w_content_match",
                     "w_author_quality", "w_freshness"]
    if any(f in data for f in weight_fields):
        profile.learning_drift = "{}"

    await db.flush()
    await db.refresh(profile)
    return profile


async def delete_profile(db: AsyncSession, profile_id: int) -> bool:
    """Delete a demand profile by ID."""
    profile = await get_profile(db, profile_id)
    if not profile:
        return False
    await db.delete(profile)
    return True


async def activate_profile(db: AsyncSession, profile_id: int) -> Optional[DemandProfile]:
    """Activate a specific profile (deactivating all others)."""
    profile = await get_profile(db, profile_id)
    if not profile:
        return None

    await _deactivate_others(db, profile_id)
    profile.is_active = True
    profile.updated_at = datetime.utcnow()
    await db.flush()
    await db.refresh(profile)
    return profile


async def _deactivate_others(db: AsyncSession, keep_id: int):
    """Deactivate all profiles except the one with keep_id."""
    await db.execute(
        update(DemandProfile)
        .where(DemandProfile.id != keep_id)
        .values(is_active=False)
    )


# ═══════════════════════════════════════════════════════════════════════════
# Import from marketplace template
# ═══════════════════════════════════════════════════════════════════════════

async def create_from_template(db: AsyncSession, template_id: str, activate: bool = False) -> Optional[DemandProfile]:
    """Create a new DemandProfile from a marketplace template JSON file."""
    template = get_marketplace_template(template_id)
    if not template:
        return None

    # Map template fields to model fields
    data = {
        "name": template.get("name", template_id),
        "description": template.get("description", ""),
        "source": "marketplace",
        "goal_type": template.get("goal_type", ""),
        "goal_keywords": json.dumps(template.get("goal_keywords", []), ensure_ascii=False),
        "negative_keywords": json.dumps(template.get("negative_keywords", []), ensure_ascii=False),
        "conversion_keywords": json.dumps(template.get("conversion_keywords", []), ensure_ascii=False),
        "w_viral_potential": template.get("w_viral_potential", 0.25),
        "w_conversion_signal": template.get("w_conversion_signal", 0.25),
        "w_content_match": template.get("w_content_match", 0.20),
        "w_author_quality": template.get("w_author_quality", 0.15),
        "w_freshness": template.get("w_freshness", 0.15),
        "preferred_content_types": json.dumps(template.get("preferred_content_types", []), ensure_ascii=False),
        "min_score_threshold": template.get("min_score_threshold", 50),
        "cross_industry": template.get("cross_industry", True),
        "usage_hint_templates": json.dumps(template.get("usage_hint_templates", []), ensure_ascii=False),
        "auto_depth": template.get("auto_depth", "to_script"),
        "auto_analyze_viral": template.get("auto_analyze_viral", True),
        "auto_analyze_threshold": template.get("auto_analyze_threshold", 75),
        "is_active": activate,
    }

    profile = DemandProfile(**data)
    db.add(profile)
    await db.flush()
    await db.refresh(profile)

    if activate:
        await _deactivate_others(db, profile.id)

    return profile


# ═══════════════════════════════════════════════════════════════════════════
# Auto-generate from CompanyProfile
# ═══════════════════════════════════════════════════════════════════════════

async def auto_generate_from_company(db: AsyncSession) -> Optional[DemandProfile]:
    """Auto-generate a default DemandProfile from the active CompanyProfile.

    Used on first startup or when no DemandProfile exists yet.
    Attempts to infer goal_type, keywords, and content types from the company's
    industry, products, and target audience.
    """
    # Get active company profile
    result = await db.execute(
        select(CompanyProfile).where(CompanyProfile.is_active == True)  # noqa: E712
    )
    company = result.scalar_one_or_none()

    if not company:
        # No company profile, create a minimal default
        return await create_profile(db, {
            "name": "默认需求模板",
            "description": "系统自动创建的默认模板，请根据企业需求修改",
            "source": "custom",
            "goal_type": "投流获客",
            "is_active": True,
        })

    # Infer keywords from company data
    goal_keywords = []
    if company.industry:
        goal_keywords.append(company.industry)
    if company.products:
        # Extract first few product mentions as keywords
        products = company.products.replace("，", ",").replace("、", ",")
        for p in products.split(",")[:5]:
            p = p.strip()
            if p and len(p) <= 20:
                goal_keywords.append(p)

    # Infer negative keywords from forbidden words
    negative_keywords = []
    if company.forbidden_words:
        try:
            negative_keywords = json.loads(company.forbidden_words)
        except (json.JSONDecodeError, TypeError):
            pass

    # Try to match best template based on industry
    industry = (company.industry or "").lower()
    template_mapping = {
        "装修": "home_decoration", "家装": "home_decoration", "定制": "home_decoration",
        "建材": "home_decoration", "家居": "home_decoration",
        "教育": "education", "培训": "education", "考研": "education",
        "美妆": "beauty", "护肤": "beauty", "化妆": "beauty",
        "电商": "ecommerce", "带货": "ecommerce",
        "餐饮": "local_business", "美食": "local_business",
        "工厂": "b2b_industrial", "供应链": "b2b_industrial", "批发": "b2b_industrial",
    }

    matched_template_id = None
    for keyword, template_id in template_mapping.items():
        if keyword in industry:
            matched_template_id = template_id
            break

    if matched_template_id:
        # Use the matched template as a base, but override with company-specific data
        profile = await create_from_template(db, matched_template_id, activate=True)
        if profile:
            # Merge company keywords into template keywords
            existing_keywords = json.loads(profile.goal_keywords or "[]")
            merged_keywords = list(dict.fromkeys(existing_keywords + goal_keywords))  # deduplicate, preserve order
            profile.goal_keywords = json.dumps(merged_keywords, ensure_ascii=False)
            profile.name = f"{company.name or '企业'}的{profile.name}模板"
            profile.description = f"基于企业画像自动生成 — {company.industry or ''} {company.name or ''}"
            if negative_keywords:
                existing_neg = json.loads(profile.negative_keywords or "[]")
                merged_neg = list(dict.fromkeys(existing_neg + negative_keywords))
                profile.negative_keywords = json.dumps(merged_neg, ensure_ascii=False)
            await db.flush()
            return profile

    # No matching template, create generic profile from company data
    return await create_profile(db, {
        "name": f"{company.name or '企业'}的需求模板",
        "description": f"基于企业画像自动生成 — {company.industry or ''} {company.name or ''}",
        "source": "custom",
        "goal_type": "投流获客",
        "goal_keywords": goal_keywords,
        "negative_keywords": negative_keywords,
        "conversion_keywords": ["多少钱", "怎么买", "链接", "同款", "在哪买", "价格", "联系方式"],
        "preferred_content_types": ["转化", "教程", "种草"],
        "is_active": True,
    })


# ═══════════════════════════════════════════════════════════════════════════
# Startup: ensure at least one DemandProfile exists
# ═══════════════════════════════════════════════════════════════════════════

async def ensure_default_profile(db: AsyncSession) -> DemandProfile:
    """Called on app startup. Ensures at least one DemandProfile exists and is active.

    Priority:
    1. If an active profile exists, return it
    2. If profiles exist but none active, activate the newest
    3. If no profiles exist, auto-generate from CompanyProfile
    """
    # Check for active profile
    active = await get_active_profile(db)
    if active:
        return active

    # Check for any profile
    profiles = await list_profiles(db)
    if profiles:
        # Activate the newest one
        return await activate_profile(db, profiles[0].id)

    # No profiles at all — auto-generate
    profile = await auto_generate_from_company(db)
    logger.info(f"Auto-generated default DemandProfile: {profile.name if profile else 'N/A'}")
    return profile
