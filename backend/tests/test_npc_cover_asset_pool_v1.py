import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))

import streamify_world_v1


def test_npc_cover_pool_loaded():
    pool = streamify_world_v1.npc_cover_pool()
    assert len(pool) >= 50
    assert all(c.get('id') and c.get('url') for c in pool[:10])
    assert all(c['url'].startswith('/api/assets/npc-covers/') for c in pool[:10])


def test_npc_cover_pick_is_stable_for_same_release():
    a = streamify_world_v1.choose_npc_cover_asset(
        release_id='rel-abc', artist_id='npc-a', title='Mirror Sky'
    )
    b = streamify_world_v1.choose_npc_cover_asset(
        release_id='rel-abc', artist_id='npc-a', title='Mirror Sky'
    )
    assert a and b
    assert a['id'] == b['id']


def test_npc_cover_avoids_recent_when_possible():
    first = streamify_world_v1.choose_npc_cover_asset(
        release_id='rel-repeat', artist_id='npc-a', title='Heatwave'
    )
    assert first
    second = streamify_world_v1.choose_npc_cover_asset(
        release_id='rel-repeat', artist_id='npc-a', title='Heatwave',
        recent_asset_ids=[first['id']],
    )
    assert second
    assert second['id'] != first['id']


def test_npc_cover_asset_payload_shape():
    asset = streamify_world_v1.choose_npc_cover_asset(
        release_id='rel-shape', artist_id='npc-b', title='Neon Lights'
    )
    payload = streamify_world_v1.npc_cover_asset_payload(asset)
    assert payload['cover_source'] == 'asset_pool'
    assert payload['cover_asset_id'].startswith('npc_cover_')
    assert payload['cover_image_url'].startswith('/api/assets/npc-covers/')
