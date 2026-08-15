# Rising Star System Agents

Sprint 2.1G creates the shared contract for future system agents. This folder is
not a giant refactor. It is the rulebook and tiny helper layer that future
sprints should use when a system starts making Core-aware decisions.

## Current rule

```txt
Core Reality Engine = truth.
System agent = interpreter for one system.
Router/API = thin delivery/action layer.
Frontend = player-facing explanation.
Optional LLM = text polish only, never balance authority.
```

## Future agents

```txt
listener_agent.py
streamify_agent.py
space_agent.py
billbowl_agent.py
press_agent.py
release_catalog_agent.py
npc_agent.py
events_agent.py
label_agent.py
tour_agent.py
manager_agent.py
awards_agent.py
```

Agents should return decisions with reasons and debug metadata so QA can explain
why something happened. They should not mutate saves directly or call online LLMs
inside balance logic.

## Implemented agents

### Listener Agent — Sprint 2.2

`listener_agent.py` owns Monthly Listener Dynamics V1. It converts Core-derived
artist/release context into:

```txt
current_monthly_listeners
loyal_monthly_listeners
temporary_release_audience
listener_momentum
```

It returns `AgentDecision` metadata and is called through the legacy
`streamify_world_v1.apply_listener_realism()` compatibility function.



### Streamify Agent — Sprint 2.3

`streamify_agent.py` owns Streamify platform interpretation for playlist pitch,
discovery signals and For Artists platform insights. It attaches standard
`AgentDecision` metadata to pitch/promote-info responses and exposes platform
insights in For Artists while leaving the legacy Streamify math stable.

## Sprint 2.3A note

Streamify playlist rotation now includes deterministic headline freshness hardening for viral/discovery playlists. This keeps playlists from acting like frozen charts while preserving Core Reality Engine authority and Streamify Agent interpretation. QA_03 stress mode also covers more cross-app systems after each agent sprint.



## Sprint 2.3B note

Streamify now has a lightweight Background Artist Pool Lite. These fictional artists are not full NPCs and are not Billbowl entities; they are deterministic Streamify depth/barrier rows used for Fresh Finds, rising/discovery shelves and Top Global Artists progression depth. Reality/Pacing QA V1 begins checking whether early progression feels plausible, not only whether routes return 200 OK.

## Sprint 2.3C note

`title_agent.py` adds a deterministic Title Intelligence Agent. It uses expanded universal English title banks, avoids recent duplicate titles, and returns QA-readable metadata. It is intentionally not genre-locked and does not use an online LLM. Player manual release titles are preserved.

## Sprint 2.3D note

`title_agent.py` now exposes title-family normalization and modifier-pressure controls. `title_registry_v2_3d.py` owns active-world reservations and NPC-only migration; it is a persistence/helper layer, not a new balance authority.

## Sprint 2.4 — Space Agent V1.5

`space_agent.py` is the deterministic public-reaction interpreter for Space.
It reads persisted/Core-derived signals and returns whether a real event deserves
conversation, the bounded reaction scale (`micro` through `cultural`), credible
account families, freshness TTL and QA metadata. It never writes posts or
changes balance values itself.

Space Agent rules:

```txt
No verified cause -> no invented public reaction.
Small player event -> small/local acknowledgement.
Large chart/playlist/market signal -> proportionally larger conversation.
Background artists -> no public Space profile/life.
Core decides truth; Space Agent interprets; templates write copy.
```

Sprint 2.4 also adds reaction-memory cooldowns and status scores for causality,
repetition, player overexposure and account consistency.


## Sprint 2.4C integration note

`npc_catalog_timeline.py` and `space_identity.py` are deterministic policy and
identity helpers, not new balance authorities. The Space Agent continues to
interpret real events; the helpers ensure those events come from a coherent NPC
timeline and that non-official accounts cannot borrow official artist avatars.
The existing NPC annual release system remains authoritative and is defensively
capped at three albums per playable year.


## Sprint 2.5 — Release / Catalog / Covers Agent

`release_catalog_agent.py` classifies release lifecycle state and owns the
canonical artwork-owner rules used by Streamify, Billbowl and release detail
surfaces. It is pure and QA-readable; it does not persist releases or calculate
chart positions. `billbowl_catalog_bridge.py` remains a Billbowl service helper,
not an agent: it turns existing aggregate NPC career history into chart-only
catalog anchors when the 200-position projects chart lacks eligible rows.

## Sprint 2.6 — Billbowl Chart & Editorial Agent V2

`billbowl_agent.py` interprets Core/world chart candidates after the pure scoring
engine has calculated raw support. It owns bounded chart memory, causal movement
reasons, chart-wide badge selection, Rising Watch eligibility, editorial event
selection and QA-readable audits.

```txt
Core/world support -> raw chart points
Billbowl Agent -> bounded memory, movement, badges, discovery/editorial decisions
Billbowl persistence/router -> snapshots and delivery
Space/Magazine/Radar -> bounded reactions and presentation
```

The agent does not invent streams, mutate money/listeners or call an online LLM.
Legacy can stabilize context but cannot guarantee a weekly rank without current
support.

## Sprint 2.6A — Space exposure and diversity guard

`space_agent.py` now also publishes stage-aware player reaction budgets and weekly event-selection caps. The write layer uses these limits only after a causal reaction plan exists. NPC Billbowl world highlights are target-aware, rendered reaction bodies are remembered by hash, and exact copy is suppressed rather than repeated.

## Sprint 2.7 — Press Calendar / Media Agent

`press_agent.py` is the deterministic media-opportunity interpreter. Core
Reality remains authoritative for stage, hype and reach. The Press Agent applies
outlet tier, timing, rolling appearance caps, outlet/format cooldowns,
relationship state, press fatigue and public-reaction scale. It never writes to
MongoDB and never grants direct Billbowl points.

```txt
Core Reality -> stage/reach truth
Press Agent -> eligibility, timing, reasons, fatigue/relationship context
Press persistence -> calendar, Messages, completion and bounded effects
Space -> proportional reaction only after a completed appearance
```

Sprint 2.7 also carries the 2.6A text-reservoir fix: when a valid event exhausts
its static reaction templates, Space builds a grounded dynamic fallback from
real event fields instead of repeating an existing body.

## Sprint 3.0–3.0D4 — Events / Festival Agent V3

`events_agent.py` interprets Core stage, real audience, heat, market demand, live
skills and the player's festival relationship into eligibility, organic invites,
billing, ranked application decisions, manual contract negotiation and stage-aware
performance outcomes. It is pure and never writes saves.

`festival_application_intelligence.py` owns the D4 deterministic intelligence:
real candidate ranking, available-slot cutoff, relationship memory, withdrawal/
no-show penalties and counter-offer leverage.

`events_system.py` applies and persists Agent decisions, calendar contracts,
applications, negotiations, finance, outcomes and history. The player can apply,
negotiate, accept, decline or withdraw manually. Manager sourcing and automatic
negotiation remain disabled until the dedicated Manager sprint.

The Agent contract always exposes decisions, reasons, scores, payload and debug
metadata. Legacy pending applications keep their old deterministic resolution
without regenerating saves.
