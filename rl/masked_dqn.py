"""
masked_dqn.py — DQN with action masking from observation.

MaskedDQN subclasses stable-baselines3 DQN and applies masks derived from
indices [3] (min_green_flag) and [4] (time_in_phase_norm) and [0:3] (phase
one-hot) in the observation vector (obs_v2 layout).

Masking rules (C2):
  - min_green not reached (obs[3] == 0): only current phase is valid.
  - time_in_phase_norm >= 1.0 (obs[4] >= 1.0): current phase is invalid.
  - Otherwise: all phases valid.

Masking is applied:
  - During action selection (predict): Q[invalid] = -inf before argmax.
  - During training target computation: max_a Q(s', a) uses only valid actions.

Usage:
    model = MaskedDQN("MlpPolicy", env, verbose=1, ...)
    model.learn(total_timesteps=200_000)
    action, _ = model.predict(obs, deterministic=True)
"""

from __future__ import annotations

from typing import Optional, Tuple, Union
import numpy as np
import torch as th
from stable_baselines3 import DQN
from stable_baselines3.common.type_aliases import GymEnv


OBS_PHASE_SLICE = slice(0, 3)   # phase one-hot
OBS_MIN_GREEN   = 3             # min_green_flag
OBS_TIME_NORM   = 4             # time_in_phase_norm
N_PHASES        = 3
OBS_V2_SIZE     = 28
PHASE_TRAM      = 1             # Tram + right turns
OBS_TRAM_WAIT   = 28           # V2 only: tram_max_wait / t_max (present iff obs_dim==29)


def _mask_from_obs(obs_tensor: th.Tensor, apply_tram_force: bool = True) -> th.Tensor:
    """
    Compute action mask from batch of obs_v2 observations.
    obs_tensor: (batch, obs_dim)
    Returns: (batch, N_PHASES) float tensor, 1=valid, 0=invalid.
    apply_tram_force: if False, the V2 tram-service force (29-dim obs) is NOT applied —
    only the min/max-green mask remains. Used for the "mask off, feature on" evaluation
    (obs stays 29-dim so the model sees the tram-wait feature, but phase 1 is not forced).
    """
    batch = obs_tensor.shape[0]
    mask = th.ones(batch, N_PHASES, dtype=th.float32, device=obs_tensor.device)

    current_phase = obs_tensor[:, OBS_PHASE_SLICE].argmax(dim=1)  # (batch,)
    min_green_ok  = obs_tensor[:, OBS_MIN_GREEN] > 0.5             # bool (batch,)
    exhausted     = obs_tensor[:, OBS_TIME_NORM] >= 1.0            # bool (batch,)

    # Where min_green not reached: only current phase valid
    not_ok_idx = (~min_green_ok).nonzero(as_tuple=True)[0]
    if len(not_ok_idx):
        mask[not_ok_idx, :] = 0.0
        mask[not_ok_idx, current_phase[not_ok_idx]] = 1.0

    # Where exhausted: current phase invalid (overrides min_green check if both fire)
    # Note: exhausted implies min_green was reached (max_green > min_green), so
    # this only sets valid cases back to all-valid minus current.
    ex_idx = (exhausted & min_green_ok).nonzero(as_tuple=True)[0]
    if len(ex_idx):
        mask[ex_idx, :] = 1.0
        mask[ex_idx, current_phase[ex_idx]] = 0.0

    # V2 tram-service mask: obs has a 29th feature (tram_max_wait / t_max). When it
    # reaches 1.0 (tram waited >= t_max) AND a switch is allowed (min_green ok),
    # force ONLY the Tram+rights phase. Obs-derived so it also applies in the target.
    if apply_tram_force and obs_tensor.shape[1] > OBS_V2_SIZE:
        tram_forced = (obs_tensor[:, OBS_TRAM_WAIT] >= 1.0) & min_green_ok
        f_idx = tram_forced.nonzero(as_tuple=True)[0]
        if len(f_idx):
            mask[f_idx, :] = 0.0
            mask[f_idx, PHASE_TRAM] = 1.0

    return mask


class MaskedDQN(DQN):
    """
    DQN with action masking from obs_v2 layout.

    Differences from vanilla DQN:
      predict(): applies mask → Q[invalid] = -inf → argmax on valid only.
      train():   applies mask to target Q-values → max over valid actions only.
    """

    def predict(
        self,
        observation: Union[np.ndarray, dict],
        state=None,
        episode_start=None,
        deterministic: bool = False,
        apply_tram_force: bool = True,
    ) -> Tuple[np.ndarray, Optional[tuple]]:
        obs_np = np.array(observation)
        single = (obs_np.ndim == 1)
        if single:
            obs_np = obs_np[np.newaxis, :]

        obs_tensor = th.tensor(obs_np, dtype=th.float32, device=self.device)

        with th.no_grad():
            q_values = self.q_net(obs_tensor)  # (batch, n_actions)

        mask = _mask_from_obs(obs_tensor, apply_tram_force=apply_tram_force)
        q_masked = q_values.clone()
        q_masked[mask < 0.5] = float("-inf")

        actions = q_masked.argmax(dim=1).cpu().numpy()
        if single:
            actions = actions[0]
        return actions, state

    def train(self, gradient_steps: int, batch_size: int = 100) -> None:
        # Delegate most of training to parent, then override the target Q computation
        # via monkey-patching the target network's forward pass for this batch.
        # Strategy: override _on_step → not available cleanly. Instead, override
        # the internal _predict_q call in the training loop.
        #
        # The cleanest approach for sb3 DQN is to override the `train` method
        # to apply masking when computing max Q(s', a) for the target.
        for _ in range(gradient_steps):
            # Sample a batch
            if self.replay_buffer.size() < batch_size:
                return

            replay_data = self.replay_buffer.sample(
                batch_size, env=self._vec_normalize_env
            )

            with th.no_grad():
                # Next Q-values from target network
                next_q = self.q_net_target(replay_data.next_observations)
                # Apply mask from next_observations
                next_mask = _mask_from_obs(replay_data.next_observations.float())
                next_q_masked = next_q.clone()
                next_q_masked[next_mask < 0.5] = float("-inf")
                # max over valid actions; fall back to 0 if all masked (shouldn't happen)
                next_q_max, _ = next_q_masked.max(dim=1)
                next_q_max = th.where(
                    th.isinf(next_q_max),
                    th.zeros_like(next_q_max),
                    next_q_max,
                )
                target_q = (
                    replay_data.rewards.flatten()
                    + (1 - replay_data.dones.flatten()) * self.gamma * next_q_max
                )

            # Current Q-values
            current_q = self.q_net(replay_data.observations)
            actions = replay_data.actions.long().flatten()
            current_q_taken = current_q.gather(1, actions.unsqueeze(1)).squeeze(1)

            loss = th.nn.functional.smooth_l1_loss(current_q_taken, target_q)
            # Expose the TD loss for logging (SB3 does not otherwise record it here).
            self._last_td_loss = float(loss.item())
            try:
                self.logger.record("train/loss", self._last_td_loss)
            except Exception:
                pass

            self.policy.optimizer.zero_grad()
            loss.backward()
            th.nn.utils.clip_grad_norm_(self.policy.parameters(), self.max_grad_norm)
            self.policy.optimizer.step()

            self._n_updates += 1
            if self._n_updates % self.target_update_interval == 0:
                # Polyak update (tau=1 for hard update, which is sb3 default)
                for param, target_param in zip(
                    self.q_net.parameters(), self.q_net_target.parameters()
                ):
                    target_param.data.copy_(
                        self.tau * param.data + (1 - self.tau) * target_param.data
                    )
