"""Streamify Regional Stats V1.1 helpers.

These helpers prepare For Artists regional analytics without creating public
regional charts yet. Keep the logic framework-free so streamify_router.py stays
as a thin route layer and server.py remains untouched.
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional

import cover_resolver
import market_engine

OFFICIAL_MARKETS = list(market_engine.OFFICIAL_MARKETS)

MARKET_LABELS_PT: Dict[str, str] = {
    "USA": "Estados Unidos",
    "Canada": "Canadá",
    "UK": "Reino Unido",
    "Brazil": "Brasil",
    "Latin America": "América Latina",
    "Europe": "Europa",
    "Africa": "África",
    "Asia": "Ásia",
    "Japan": "Japão",
    "South Korea": "Coreia do Sul",
    "Oceania": "Oceania",
}

# Lightweight country proxy for For Artists. This is not a chart and not a full
# geolocation system; it gives the player a friendlier readout from official
# markets until a deeper market/country simulation exists.
MARKET_COUNTRY_PROXY: Dict[str, List[tuple[str, float]]] = {
    "USA": [("Estados Unidos", 1.0)],
    "Canada": [("Canadá", 1.0)],
    "UK": [("Reino Unido", 1.0)],
    "Brazil": [("Brasil", 1.0)],
    "Latin America": [("México", 0.30), ("Argentina", 0.22), ("Colômbia", 0.18), ("Chile", 0.15), ("Peru", 0.15)],
    "Europe": [("Alemanha", 0.22), ("França", 0.18), ("Espanha", 0.17), ("Itália", 0.15), ("Países Baixos", 0.14), ("Suécia", 0.14)],
    "Africa": [("Nigéria", 0.40), ("África do Sul", 0.25), ("Quênia", 0.18), ("Gana", 0.17)],
    "Asia": [("Filipinas", 0.30), ("Indonésia", 0.25), ("Índia", 0.22), ("China", 0.13), ("Tailândia", 0.10)],
    "Japan": [("Japão", 1.0)],
    "South Korea": [("Coreia do Sul", 1.0)],
    "Oceania": [("Austrália", 0.65), ("Nova Zelândia", 0.35)],
}


def _int(value: Any) -> int:
    try:
        return max(0, int(float(value or 0)))
    except Exception:
        return 0


def _float(value: Any) -> float:
    try:
        v = float(value or 0)
        if v != v:
            return 0.0
        return max(0.0, v)
    except Exception:
        return 0.0


def _clean_stream_map(raw: Optional[Dict[str, Any]]) -> Dict[str, int]:
    raw = raw or {}
    return {m: _int(raw.get(m)) for m in OFFICIAL_MARKETS}


def aggregate_release_markets(releases: Iterable[Dict[str, Any]]) -> Dict[str, Dict[str, int]]:
    """Aggregate weekly/total release streams by official market."""
    total = {m: 0 for m in OFFICIAL_MARKETS}
    weekly = {m: 0 for m in OFFICIAL_MARKETS}
    for release in releases or []:
        total_map = _clean_stream_map(release.get("market_total_streams") or release.get("region_breakdown") or {})
        weekly_map = _clean_stream_map(release.get("market_weekly_streams") or {})
        for market in OFFICIAL_MARKETS:
            total[market] += total_map.get(market, 0)
            weekly[market] += weekly_map.get(market, 0)
    return {"total": total, "weekly": weekly}


def country_breakdown_from_markets(market_totals: Dict[str, Any], *, limit: int = 10) -> List[Dict[str, Any]]:
    countries: List[Dict[str, Any]] = []
    for market in OFFICIAL_MARKETS:
        streams = _int((market_totals or {}).get(market))
        if streams <= 0:
            continue
        for country, share in MARKET_COUNTRY_PROXY.get(market, []):
            countries.append({
                "country": country,
                "region": market,
                "market_label": MARKET_LABELS_PT.get(market, market),
                "streams": int(streams * float(share)),
            })
    countries.sort(key=lambda x: x["streams"], reverse=True)
    return countries[:limit]


def market_breakdown_payload(
    artist: Dict[str, Any],
    releases: List[Dict[str, Any]],
    *,
    limit: Optional[int] = None,
) -> List[Dict[str, Any]]:
    aggregates = aggregate_release_markets(releases)
    total_map = aggregates["total"]
    weekly_map = aggregates["weekly"]
    listeners = market_engine.clean_count_market_map(artist.get("regional_listeners") or {})
    popularity = market_engine.clean_market_map(artist.get("regional_popularity") or {})
    deltas = market_engine.clean_market_map(artist.get("regional_popularity_delta") or {})
    total_global = sum(total_map.values())

    rows: List[Dict[str, Any]] = []
    for market in OFFICIAL_MARKETS:
        total_streams = _int(total_map.get(market))
        weekly_streams = _int(weekly_map.get(market))
        if total_streams <= 0 and weekly_streams <= 0 and _int(listeners.get(market)) <= 0 and _float(popularity.get(market)) <= 0:
            continue
        share = round(total_streams / total_global, 4) if total_global else 0.0
        delta = round(_float(deltas.get(market)), 4)
        if delta >= 0.45:
            momentum = "rising"
        elif delta <= -0.15:
            momentum = "cooling"
        elif weekly_streams > 0:
            momentum = "active"
        else:
            momentum = "stable"
        rows.append({
            "market": market,
            "label": MARKET_LABELS_PT.get(market, market),
            "total_streams": total_streams,
            "weekly_streams": weekly_streams,
            "listeners": _int(listeners.get(market)),
            "popularity": round(_float(popularity.get(market)), 2),
            "popularity_delta": delta,
            "share": share,
            "momentum": momentum,
        })

    rows.sort(key=lambda x: (x["total_streams"], x["weekly_streams"], x["listeners"], x["popularity"]), reverse=True)
    for idx, row in enumerate(rows, start=1):
        row["rank"] = idx
    return rows[:limit] if limit else rows


def release_market_performance(releases: List[Dict[str, Any]], *, limit: int = 6) -> List[Dict[str, Any]]:
    ordered = sorted(releases or [], key=lambda x: x.get("release_week", 0), reverse=True)
    out: List[Dict[str, Any]] = []
    for release in ordered[:limit]:
        total_map = _clean_stream_map(release.get("market_total_streams") or release.get("region_breakdown") or {})
        weekly_map = _clean_stream_map(release.get("market_weekly_streams") or {})
        top_total = market_engine.top_markets(total_map, limit=3)
        top_weekly = market_engine.top_markets(weekly_map, limit=3)
        primary = release.get("primary_market") or (top_total[0]["market"] if top_total else None)
        out.append({
            "id": release.get("id"),
            "title": release.get("title"),
            "release_type": release.get("release_type"),
            "total_streams": _int(release.get("total_streams")),
            "weekly_streams": _int(release.get("weekly_streams")),
            "primary_market": primary,
            "primary_market_label": MARKET_LABELS_PT.get(primary or "", primary),
            "top_markets": top_total,
            "top_weekly_markets": top_weekly,
            **cover_resolver.resolve_cover_payload(release),
        })
    return out


def market_insights(artist: Dict[str, Any], releases: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    aggregates = aggregate_release_markets(releases)
    total_map = aggregates["total"]
    weekly_map = aggregates["weekly"]
    total_top = market_engine.top_markets(total_map, limit=3)
    weekly_top = market_engine.top_markets(weekly_map, limit=3)
    breakdown = market_breakdown_payload(artist, releases, limit=11)
    insights: List[Dict[str, Any]] = []

    if total_top:
        top = total_top[0]
        insights.append({
            "kind": "strongest_market",
            "market": top["market"],
            "title": f"Base mais forte: {MARKET_LABELS_PT.get(top['market'], top['market'])}",
            "body": f"{round(top.get('share', 0) * 100)}% dos streams totais vêm desse mercado.",
        })

    if weekly_top:
        top = weekly_top[0]
        insights.append({
            "kind": "weekly_focus",
            "market": top["market"],
            "title": f"Semana aquecida em {MARKET_LABELS_PT.get(top['market'], top['market'])}",
            "body": f"{top.get('streams', 0):,} streams vieram desse mercado na semana atual.".replace(",", "."),
        })

    rising = [row for row in breakdown if _float(row.get("popularity_delta")) > 0]
    rising.sort(key=lambda x: x.get("popularity_delta", 0), reverse=True)
    if rising:
        top_rising = rising[0]
        insights.append({
            "kind": "rising_market",
            "market": top_rising["market"],
            "title": f"Popularidade subindo em {top_rising['label']}",
            "body": f"+{round(float(top_rising.get('popularity_delta') or 0), 2)} de força regional após os últimos resultados.",
        })

    if not insights:
        home = artist.get("home_market") or "USA"
        insights.append({
            "kind": "early_stage",
            "market": home,
            "title": "Dados regionais ainda em formação",
            "body": "Lance músicas, promova em mercados específicos e avance semanas para revelar seus principais mercados.",
        })

    return insights[:3]


def build_for_artists_regional_payload(artist: Dict[str, Any], releases: List[Dict[str, Any]]) -> Dict[str, Any]:
    aggregates = aggregate_release_markets(releases)
    total_map = aggregates["total"]
    weekly_map = aggregates["weekly"]
    top_total = market_engine.top_markets(total_map, limit=8)
    top_weekly = market_engine.top_markets(weekly_map, limit=5)
    breakdown = market_breakdown_payload(artist, releases)
    primary = artist.get("primary_market") or (top_total[0]["market"] if top_total else artist.get("home_market"))
    active_markets = sum(1 for row in breakdown if _int(row.get("total_streams")) > 0 or _int(row.get("listeners")) > 0)
    return {
        "top_markets": top_total,
        "top_weekly_markets": top_weekly,
        "market_breakdown": breakdown,
        "countries": country_breakdown_from_markets(total_map, limit=12),
        "release_market_performance": release_market_performance(releases, limit=6),
        "market_insights": market_insights(artist, releases),
        "regional_summary": {
            "primary_market": primary,
            "primary_market_label": MARKET_LABELS_PT.get(primary or "", primary),
            "active_markets": active_markets,
            "global_streams": sum(total_map.values()),
            "weekly_global_streams": sum(weekly_map.values()),
            "source": "market_engine_v1_5",
            "charts_created": False,
        },
    }
