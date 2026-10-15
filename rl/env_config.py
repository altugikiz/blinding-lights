"""
env_config.py — configuration dataclass for the extended TLS environment (F3).

All flag defaults reproduce the original dqn_shared.py behaviour so that
earlier experiment results remain reproducible.

PROVISIONAL-stamping rules (from CLAUDE.md):
  - Any model trained while tram_length_m is null must be stamped PROVISIONAL.
  - reward_mode="person" requires tram_to_car_occupancy_ratio to be non-null;
    EnvFactory will refuse to build with R1 while the ratio is null.
"""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class EnvConfig:
    # ── Observation ───────────────────────────────────────────────────────────
    obs_zone_m: float = 0.0
    # 0.0 → legacy: per-lane density + queue on approach lane only (sumo-rl default)
    # 200.0 → zone-based: density + queue over 200 m upstream zone per approach group,
    #         crossing edge boundaries; normalised by zone capacity

    obs_outgoing: bool = False
    # Stage 4: if True, append one feature per departure (outgoing) lane used by the
    # reward (tls_env.DEPARTURE_LANES, from getControlledLinks incl. the two tram
    # exits): vehicles within 200 m downstream / that lane's 200 m capacity, normalised
    # exactly as the incoming densities. Default False → obs identical to stage 3/3b and
    # the golden test. Appended AFTER index 28 so the masks (obs[3],obs[4],obs[28]) are
    # unchanged.

    # ── Reward ────────────────────────────────────────────────────────────────
    reward_zone_m: float = 0.0
    # 0.0 → legacy: sumo-rl pressure reward (approach-lane halting count)
    # 200.0 → zone pressure: halting count across 200 m zone per approach group

    reward_mode: str = "vehicle"
    # "vehicle" (R0) → pressure = vehicle counts (default, backward-compatible)
    # "person"  (R1) → pressure = vehicle counts + trams × tram_to_car_occupancy_ratio
    #   NOTE: R1 is refused while tram_to_car_occupancy_ratio is None (data provenance rule)

    tram_to_car_occupancy_ratio: Optional[float] = None
    # Null = unknown. Source: not verified. Do NOT set to any guessed value.
    # Required for reward_mode="person"; EnvFactory raises ValueError while None.

    reward_scale: float = 1.0
    # Divisor applied to the (zone) pressure reward. 1.0 = raw. Set to the zone
    # saturation (≈72 veh) to map the reward to roughly [-1, 1] (N3 sanity run).

    all_red_s: int = 0
    # All-red clearance seconds inserted after every yellow before the next green
    # (PROTOCOL_ALLRED.md). 0 → identical to before (golden). >0 → TLSEnv.reset applies
    # the same TrafficSignal patch as evaluation._install_all_red (commit 9dce91b): the
    # training env then uses the exact transition logic / phase one-hot convention as the
    # evaluation env. All-red counts as neither green nor yellow.

    decision_mode: str = "legacy"
    # Study C (PROTOCOL_ALLRED_C). Only effective when all_red_s>0.
    # "legacy"     → B behaviour: the decision after a switch can land inside the all-red
    #                transition (stale obs, absorbed action).
    # "green_only" → no decision is ever requested inside a transition; on a switch the step
    #                runs the whole yellow+all-red and returns at the first green second
    #                (next_action_time = switch + max(delta_time, yellow+all_red)). At
    #                all_red_s=0 this is identical to legacy (golden unaffected).

    # ── Stage-1 variant knobs ───────────────────────────────────────────────────
    tram_service_mask: bool = False
    # V2: if a tram has waited at the stop line >= tram_t_max, only the Tram+rights
    # phase (index 1) is valid after min_green. Adds a 29th obs feature
    # (tram_max_wait / tram_t_max) so the mask is obs-derivable (used in the DQN
    # target too, not only at rollout).
    tram_t_max: float = 60.0

    tram_reward_weight: float = 1.0
    # V3: person-equivalent weighting. Each tram in the incoming pressure count is
    # weighted by this factor. 1.0 = V1. Label: "hypothetical passenger-equivalent
    # weighting, not Antalya occupancy data" (PROVISIONAL, not calibrated).

    tram_weight: float = 1.0
    # Study D: canonical name for the tram weight in the existing reward (no new term;
    # same mechanism as tram_reward_weight). 1.0 = current behaviour (byte-identical).
    # The reward uses tram_weight when it is != 1.0, else falls back to
    # tram_reward_weight (back-compat for the historical stage-1 V3/V4a/V4b runs).

    # ── Signal timing ─────────────────────────────────────────────────────────
    min_green: int = 10          # seconds (matches dqn_shared.py default)
    yellow_time: int = 3         # seconds (F3 target; dqn_shared.py used 2 historically)
    delta_time: int = 5          # decision interval in seconds (matches dqn_shared.py)

    enforce_max_green: bool = False
    # False → no forced phase change (legacy behaviour)
    # True  → force phase change after max_green seconds of continuous green
    # DESIGN PARAMETER: max_green is not derived from a measured signal plan.
    # Replace when the real Antalya signal plan timing is available.

    max_green: int = 60
    # Maximum continuous green time per phase (seconds).
    # Design parameter — not sourced from a real signal plan (none available).
    # Any model trained with this constraint must note: "max_green=60s (design parameter)".

    # ── Trams in training ─────────────────────────────────────────────────────
    use_trams: bool = False
    # False → no tram route file (legacy behaviour)
    # True  → generate tram routes for a randomly sampled 1 h window each episode

    provisional_tram_length: bool = False
    # True  → allow running with tram_length_m=null (route file stamped PROVISIONAL)
    # False → refuse to run with tram_length_m=null

    timetable_path: str = ""
    # Path to tram_t3_timetable.yaml; required when use_trams=True

    tram_window_h: float = 1.0
    # Duration of the tram window sampled per episode (hours)

    tram_window_start: str = "06:30"
    # Earliest start for the sampled tram window

    tram_window_end: str = "20:30"
    # Latest end for the sampled tram window
    # The window [start, end] must contain at least tram_window_h hours.

    # ── Misc ─────────────────────────────────────────────────────────────────
    sim_seconds: int = 3600      # episode length in seconds (matches dqn_shared.py)
    sumo_seed: int = 42          # SUMO seed for randomness

    # Training-run stamp tags (populated by EnvFactory, not set by caller)
    _stamp_tags: list = field(default_factory=list, repr=False)

    def __post_init__(self):
        if self.reward_mode not in ("vehicle", "person"):
            raise ValueError(f"reward_mode must be 'vehicle' or 'person', got {self.reward_mode!r}")
        if self.reward_mode == "person" and self.tram_to_car_occupancy_ratio is None:
            raise ValueError(
                "reward_mode='person' requires tram_to_car_occupancy_ratio to be set. "
                "The ratio is currently null (unverified). "
                "Do not guess a value; source it from operator data first."
            )
        if self.use_trams and not self.timetable_path:
            raise ValueError("use_trams=True requires timetable_path to be set.")
        if self.use_trams and not self.provisional_tram_length:
            # will be enforced by EnvFactory at runtime (tram_length_m may be null in yaml)
            pass

    def stamp(self, tag: str) -> None:
        """Record a PROVISIONAL or design-parameter tag on this config."""
        if tag not in self._stamp_tags:
            self._stamp_tags.append(tag)

    @property
    def is_provisional(self) -> bool:
        return any(t.startswith("PROVISIONAL") for t in self._stamp_tags)

    def provenance_summary(self) -> str:
        lines = [f"  obs_zone_m={self.obs_zone_m}",
                 f"  reward_zone_m={self.reward_zone_m}",
                 f"  reward_mode={self.reward_mode}",
                 f"  enforce_max_green={self.enforce_max_green} max_green={self.max_green}s (design parameter)",
                 f"  yellow_time={self.yellow_time}s",
                 f"  use_trams={self.use_trams}",
                 f"  provisional_tram_length={self.provisional_tram_length}"]
        if self._stamp_tags:
            lines.append(f"  stamps={self._stamp_tags}")
        return "\n".join(lines)
