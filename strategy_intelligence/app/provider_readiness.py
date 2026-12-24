"""Explicit readiness reporting for candidate TikTok discovery providers.

Credentials are detected but never returned. A provider is not marked active merely
because an API key exists; its connector and permitted-use review must also be complete.
"""
import os


def _present(env, *names):
    return all(bool(env.get(name, "").strip()) for name in names)


def provider_readiness(env=None):
    env = os.environ if env is None else env
    data365_key = _present(env, "GTSI_TIKTOK_DATA365_API_TOKEN")
    meltwater_keys = _present(env, "GTSI_TIKTOK_MELTWATER_API_TOKEN",
                              "GTSI_TIKTOK_MELTWATER_SAVED_SEARCH_ID")
    research_approved = env.get("GTSI_TIKTOK_RESEARCH_APPROVED", "").lower() == "true"
    research_keys = _present(env, "GTSI_TIKTOK_RESEARCH_CLIENT_KEY",
                             "GTSI_TIKTOK_RESEARCH_CLIENT_SECRET")

    return {
        "target": "public_tiktok_trade_profit_videos",
        "global_coverage_claimed": False,
        "providers": [
            {
                "id": "data365",
                "name": "Data365 TikTok API",
                "status": ("credentials_present_connector_not_implemented" if data365_key
                           else "candidate_requires_api_trial_and_terms_review"),
                "credentials_configured": data365_key,
                "connector_implemented": False,
                "capabilities_claimed_by_provider": [
                    "keyword_and_hashtag_search", "public_video_metadata",
                    "captions_or_subtitles", "engagement_metrics"
                ],
                "notes": "Third-party provider; not affiliated with TikTok. Published ToS currently limits API use to internal commercial purposes and restricts sublicensing/resale and competing products. Do not use in a distributed product without written permission/amended terms. Verify fields, coverage, quotas and retention.",
                "documentation": "https://data365.co/es/tiktok",
            },
            {
                "id": "meltwater",
                "name": "Meltwater TikTok Mentions & Discovery",
                "status": ("credentials_present_connector_not_implemented" if meltwater_keys
                           else "candidate_requires_contract_and_api_access"),
                "credentials_configured": meltwater_keys,
                "connector_implemented": False,
                "capabilities_claimed_by_provider": [
                    "organic_video_discovery", "mentions", "trending_hashtags"
                ],
                "notes": "TikTok Marketing Partner route; confirm full video speech/caption availability, API access and permitted downstream analysis in contract.",
                "documentation": "https://www.meltwater.com/en/press-releases/meltwater-joins-tiktok-marketing-partners-program",
            },
            {
                "id": "tiktok_research_api",
                "name": "TikTok Research API",
                "status": ("approved_credentials_present_but_commercial_use_not_assumed"
                           if research_approved and research_keys
                           else "not_eligible_for_this_commercial_workflow_unless_independently_qualified"),
                "credentials_configured": research_keys,
                "connector_implemented": False,
                "capabilities_claimed_by_provider": [
                    "public_video_keyword_query", "voice_to_text_when_available",
                    "public_engagement_metrics"
                ],
                "notes": "Requires approved qualifying non-commercial/public-interest research. Do not use for this commercial workflow without a genuinely qualifying approved project.",
                "documentation": "https://developers.tiktok.com/products/research-api",
            },
        ],
        "activation_requirements": [
            "Written provider permission and documented data provenance",
            "Search endpoint and quota confirmation",
            "Full speech/caption field availability confirmed on sample videos",
            "Retention and deletion terms reviewed",
            "Connector implementation and integration tests passed",
        ],
    }
