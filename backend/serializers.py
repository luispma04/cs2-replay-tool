"""
serializers.py — Convert parser.py dataclasses to Pydantic API models.
"""

from __future__ import annotations

from . import parser
from .models import (
    PlayerStateModel,
    FrameModel,
    KillEventModel,
    GrenadeTrajectoryModel,
    SmokeEventModel,
    InfernoEventModel,
    BlindEventModel,
    BuyEventModel,
    BombDropEventModel,
    RoundInfoModel,
    RoundDataModel,
    MapMetaModel,
    DemoInfoModel,
    PlayerRoundFrameModel,
    AggregatedPlayerDataModel,
    UntradedDeathModel,
    FirstContactModel,
    PlayerStatsModel,
)


def _kill(k: parser.KillEvent) -> KillEventModel:
    return KillEventModel(
        tick=k.tick,
        attacker=k.attacker,
        attacker_side=k.attacker_side,
        victim=k.victim,
        victim_side=k.victim_side,
        weapon=k.weapon,
        headshot=k.headshot,
        thrusmoke=k.thrusmoke,
        noscope=k.noscope,
        attackerblind=k.attackerblind,
        attackerinair=k.attackerinair,
        penetrated=k.penetrated,
    )


def _grenade(g: parser.GrenadeTrajectory) -> GrenadeTrajectoryModel:
    return GrenadeTrajectoryModel(
        entity_id=g.entity_id,
        grenade_type=g.grenade_type,
        thrower=g.thrower,
        thrower_side=g.thrower_side,
        path=[[x, y, float(t)] for x, y, t in g.path],
        start_tick=g.start_tick,
        land_tick=g.land_tick,
    )


def _smoke(s: parser.SmokeEvent) -> SmokeEventModel:
    return SmokeEventModel(
        x=s.x, y=s.y,
        start_tick=s.start_tick, end_tick=s.end_tick,
        thrower=s.thrower, thrower_side=s.thrower_side,
    )


def _inferno(i: parser.InfernoEvent) -> InfernoEventModel:
    return InfernoEventModel(
        x=i.x, y=i.y,
        start_tick=i.start_tick, end_tick=i.end_tick,
        thrower=i.thrower, thrower_side=i.thrower_side,
    )


def serialize_demo_info(d: parser.DemoInfo, players: list[str]) -> DemoInfoModel:
    return DemoInfoModel(
        map_name=d.map_name,
        map_meta=MapMetaModel(**d.map_meta),
        rounds=[
            RoundInfoModel(
                round_num=r.round_num,
                winner=r.winner,
                reason=r.reason,
                bomb_site=r.bomb_site,
            )
            for r in d.rounds
        ],
        players=players,
    )


def serialize_round(rd: parser.RoundData) -> RoundDataModel:
    return RoundDataModel(
        map_name=rd.map_name,
        round_num=rd.round_num,
        frames=[
            FrameModel(
                tick=f.tick,
                players=[
                    PlayerStateModel(
                        name=p.name, side=p.side,
                        x=p.x, y=p.y, z=p.z,
                        alive=p.alive, health=p.health, yaw=p.yaw,
                        flash_duration=p.flash_duration,
                        weapon=p.weapon, money=p.money,
                        kills=p.kills, deaths=p.deaths,
                        armor=p.armor, helmet=p.helmet, defuser=p.defuser,
                        is_defusing=p.is_defusing,
                        inventory=p.inventory,
                    )
                    for p in f.players
                ],
            )
            for f in rd.frames
        ],
        kill_ticks=rd.kill_ticks,
        freeze_end_tick=rd.freeze_end_tick,
        round_start_tick=rd.round_start_tick,
        kills=[_kill(k) for k in rd.kills],
        grenades=[_grenade(g) for g in rd.grenades],
        smokes=[_smoke(s) for s in rd.smokes],
        infernos=[_inferno(i) for i in rd.infernos],
        blinds=[
            BlindEventModel(player=b.player, tick=b.tick, duration=b.duration)
            for b in rd.blinds
        ],
        buys=[
            BuyEventModel(player=b.player, tick=b.tick, item=b.item, cost=b.cost)
            for b in rd.buys
        ],
        bomb_plant_tick=rd.bomb_plant_tick,
        bomb_plant_x=rd.bomb_plant_x,
        bomb_plant_y=rd.bomb_plant_y,
        bomb_defuse_tick=rd.bomb_defuse_tick,
        round_end_tick=rd.round_end_tick,
        t_score=rd.t_score,
        ct_score=rd.ct_score,
        bomb_drops=[
            BombDropEventModel(
                from_tick=bd.from_tick,
                until_tick=bd.until_tick,
                x=bd.x,
                y=bd.y,
                drop_x=bd.drop_x,
                drop_y=bd.drop_y,
            )
            for bd in rd.bomb_drops
        ],
    )


def serialize_player_rounds(pd: parser.AggregatedPlayerData) -> AggregatedPlayerDataModel:
    return AggregatedPlayerDataModel(
        player_name=pd.player_name,
        side=pd.side,
        map_name=pd.map_name,
        rounds_included=pd.rounds_included,
        frames=[
            PlayerRoundFrameModel(
                round_num=f.round_num, tick=f.tick,
                x=f.x, y=f.y, z=f.z,
                alive=f.alive, health=f.health,
                time_sec=f.time_sec, yaw=f.yaw,
            )
            for f in pd.frames
        ],
        kills=[_kill(k) for k in pd.kills],
        deaths=[_kill(k) for k in pd.deaths],
        grenades=[_grenade(g) for g in pd.grenades],
    )


def serialize_player_stats(ps: parser.PlayerStats) -> PlayerStatsModel:
    return PlayerStatsModel(
        player_name=ps.player_name,
        map_name=ps.map_name,
        all_positions={k: [[x, y] for x, y in v] for k, v in ps.all_positions.items()},
        pre_death_positions={k: [[x, y] for x, y in v] for k, v in ps.pre_death_positions.items()},
        death_positions={k: [[x, y] for x, y in v] for k, v in ps.death_positions.items()},
        untraded_deaths={
            k: [
                UntradedDeathModel(
                    round_num=ud.round_num, tick=ud.tick,
                    victim_x=ud.victim_x, victim_y=ud.victim_y,
                    attacker=ud.attacker,
                    attacker_x=ud.attacker_x, attacker_y=ud.attacker_y,
                    weapon=ud.weapon, headshot=ud.headshot,
                    time_sec=ud.time_sec, side=ud.side,
                )
                for ud in v
            ]
            for k, v in ps.untraded_deaths.items()
        },
        first_contacts={
            k: [
                FirstContactModel(
                    round_num=fc.round_num, tick=fc.tick,
                    player_x=fc.player_x, player_y=fc.player_y,
                    opponent_x=fc.opponent_x, opponent_y=fc.opponent_y,
                    player_got_kill=fc.player_got_kill,
                    opponent_name=fc.opponent_name,
                    weapon=fc.weapon, time_sec=fc.time_sec, side=fc.side,
                )
                for fc in v
            ]
            for k, v in ps.first_contacts.items()
        },
    )
