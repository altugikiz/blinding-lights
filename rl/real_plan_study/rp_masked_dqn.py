"""
rp_masked_dqn.py — MaskedDQN for the 5-action real-plan environment (PREREGISTRATION §4a, D1/D2).

Behaviour copied from rl/masked_dqn.py (the final configuration's algorithm), changed only in
the mask (5 actions, real-plan rules):
  * predict(): greedy argmax over VALID actions (like MaskedDQN.predict, which overrides SB3's
    epsilon-greedy predict; so — as in the final configuration — exploration happens only in
    SB3's warm-up phase (num_timesteps < learning_starts, unmasked uniform actions)). The
    acting mask is the scheduler's EXACT mask when action_mask is passed (evaluation) or, for a
    1-D observation, mask_fn; otherwise the observation-derived mask. NOTE: SB3 training calls
    predict with the VecEnv batch of shape (1, 31), so the greedy training action uses the
    observation-derived mask (it differs from the exact mask only under the PT re-lock guard;
    an action invalid there is replaced by the environment and counted). See PHASE_B_TESTS.md.
  * train(): identical target computation to MaskedDQN.train, with max over actions valid under
    the OBSERVATION-DERIVED mask of s' (the PT re-lock guard is not observable; it only affects
    rare states — documented in VERIFICATION.md).
  * collect_rollouts(): after a resume at a rollout end (num_timesteps % train_freq == 0, past
    learning_starts) the pending gradient update is run first; otherwise the FIRST rollout
    after a resume is shortened so gradient updates stay
    on absolute timestep multiples of train_freq (exact-resume support; no effect otherwise).

Training arms (PREREGISTRATION Amendment 2 b), attribute `arm` (runtime only, never saved):
  * "faithful" (default): the behaviour above, exactly as in Phase A.
  * "eps": masked epsilon-greedy. In a training action choice (predict with
    deterministic=False, i.e. SB3 _sample_action after warm-up) with probability
    self.exploration_rate (SB3's configured linear schedule) the action is drawn uniformly
    among the currently VALID actions of the exact mask; otherwise the masked argmax. The
    draws use numpy's global generator, which the trainer's resume state restores.
    Evaluation (deterministic=True) is greedy in both arms. The warm-up is unchanged.
  After every one-row predict, `_last_pred` holds (eps, explored, action)
  for the trainer's action log; it does not affect behaviour.

Design v2 (PREREGISTRATION Amendment 4 B), attribute `design` (runtime only, set by the trainer;
default "v1" = everything above, unchanged). Max-red depends on r_p, which is not observable, so:
  * the greedy TRAINING action uses the scheduler's exact mask (mask_fn) also for the (1, 31)
    VecEnv batch;
  * the replay buffer (MaskReplayBuffer) stores the EXECUTED action (info["executed_action"],
    i.e. after the environment replaced an invalid warm-up action) and the exact mask of the next
    state (info["action_mask"]); the bootstrap target maximises over that stored mask.
  * warm-up, epsilon schedule and exploration draws are unchanged.

Observation-derived mask (obs layout of rp_detectors.rl_observation):
  current = argmax obs[0:5]; elapsed/max = obs[6]; tram detected iff a tram distance feature
  obs[25] (T3:0) or obs[28] (T3:1) is <= 100/600; force iff obs[30] >= 1.
"""
from __future__ import annotations

import numpy as np
import torch as th
from stable_baselines3 import DQN
from stable_baselines3.common.buffers import ReplayBuffer
from stable_baselines3.common.type_aliases import TrainFreq, TrainFrequencyUnit

N_ACT = 5
PT = 4
_DET = (100.0 + 1e-3) / 600.0


def mask_from_obs(obs: th.Tensor) -> th.Tensor:
    b = obs.shape[0]
    m = th.zeros(b, N_ACT, dtype=th.float32, device=obs.device)
    cur = obs[:, 0:5].argmax(dim=1)
    exhausted = obs[:, 6] >= 1.0
    detected = (obs[:, 25] <= _DET) | (obs[:, 28] <= _DET)
    forced = obs[:, 30] >= 1.0
    m[:, 0:4] = 1.0
    rows = th.arange(b, device=obs.device)
    is_pt = cur == PT
    # vehicle phase current: hold valid iff not exhausted
    m[rows, cur] = th.where(is_pt, m[rows, cur], (~exhausted).float())
    # PT: as new phase iff detected; as hold iff detected and not exhausted
    m[:, PT] = th.where(is_pt, (detected & ~exhausted).float(), detected.float())
    # shared 60 s force
    f_new = forced & ~is_pt
    f_hold = forced & is_pt & ~exhausted
    for sel in (f_new, f_hold):
        idx = sel.nonzero(as_tuple=True)[0]
        if len(idx):
            m[idx, :] = 0.0
            m[idx, PT] = 1.0
    return m


ARMS = ("faithful", "eps")


class MaskReplayBuffer(ReplayBuffer):
    """v2 replay buffer: also stores the exact action mask of the next state. Sampling consumes
    exactly the same random draws as ReplayBuffer (the masks are read at the sampled indices;
    one environment, so the environment index is 0)."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        assert self.n_envs == 1, "MaskReplayBuffer supports one environment"
        self.next_masks = np.ones((self.buffer_size, self.n_envs, N_ACT), dtype=np.float32)
        self.last_next_masks = None

    def add(self, obs, next_obs, action, reward, done, infos):
        m = infos[0].get("action_mask")
        self.next_masks[self.pos] = np.ones(N_ACT, np.float32) if m is None else np.asarray(m, np.float32)
        super().add(obs, next_obs, action, reward, done, infos)

    def _get_samples(self, batch_inds, env=None):
        samples = super()._get_samples(batch_inds, env=env)
        self.last_next_masks = self.to_torch(self.next_masks[batch_inds, 0, :])
        return samples


class RPMaskedDQN(DQN):
    arm = "faithful"          # training arm (Amendment 2 b); set by the training script
    design = "v1"             # design (Amendment 4); set by the training script
    _last_pred = None         # (eps, explored, action) of the last one-row predict
    mask_fn = None            # set by the training script: callable -> exact mask (np array)
    _resume_align = None      # steps for the first rollout after a resume
    _resume_train_first = False   # resume exactly at a rollout end: run its pending update first
    _post_step_hook = None    # one-shot callable run at the END of _on_step (resume save)

    def _excluded_save_params(self):
        # runtime-only attributes: never pickled into model files
        return super()._excluded_save_params() + ["mask_fn", "_post_step_hook", "_resume_align",
                                                  "_resume_train_first",
                                                  "arm", "_last_pred", "design"]

    def _on_step(self) -> None:
        # SB3 collect_rollouts order: env.step -> callback.on_step -> _store_transition ->
        # _on_step. Running the resume save here (not in the callback) makes the saved replay
        # buffer contain the step's transition and _n_calls include the step.
        super()._on_step()
        if self._post_step_hook is not None:
            hook, self._post_step_hook = self._post_step_hook, None
            hook()

    def predict(self, observation, state=None, episode_start=None, deterministic=False,
                action_mask=None):
        obs_np = np.array(observation, dtype=np.float32)
        single = obs_np.ndim == 1
        if single:
            obs_np = obs_np[np.newaxis, :]
        obs_t = th.tensor(obs_np, dtype=th.float32, device=self.device)
        with th.no_grad():
            q = self.q_net(obs_t)
        if action_mask is None and self.mask_fn is not None and (
                single or (self.design == "v2" and obs_np.shape[0] == 1)):
            action_mask = self.mask_fn()
        if action_mask is not None:
            m = th.tensor(np.asarray(action_mask, dtype=np.float32).reshape(1, -1).repeat(
                obs_np.shape[0], axis=0), device=self.device)
        else:
            m = mask_from_obs(obs_t)
        q = q.clone()
        q[m < 0.5] = float("-inf")
        a = q.argmax(dim=1).cpu().numpy()
        if obs_np.shape[0] == 1:
            # SB3 training passes the VecEnv batch (1, 31) here, so `single` is False in
            # training and the greedy choice above uses the observation-derived mask (as in
            # Phase A). Exploration (eps arm) draws among the EXACT mask's valid actions.
            eps = float(self.exploration_rate)
            explored = False
            if self.arm == "eps" and not deterministic:
                if action_mask is not None:
                    exact = np.asarray(action_mask, dtype=np.float32).reshape(-1)
                elif self.mask_fn is not None:
                    exact = np.asarray(self.mask_fn(), dtype=np.float32).reshape(-1)
                else:
                    exact = m[0].cpu().numpy()
                valid = np.flatnonzero(exact > 0.5)
                if np.random.rand() < eps:
                    a = np.array([valid[np.random.randint(len(valid))]], dtype=a.dtype)
                    explored = True
            elif self.arm not in ARMS:
                raise ValueError(f"unknown arm {self.arm!r}")
            self._last_pred = (0.0 if deterministic else eps, explored, int(a[0]))
        return (a[0] if single else a), state

    def _store_transition(self, replay_buffer, buffer_action, new_obs, reward, dones, infos):
        if self.design == "v2":
            # store the action the environment EXECUTED (differs only for an invalid warm-up
            # action, which the environment replaced)
            buffer_action = np.array([int(i["executed_action"]) for i in infos],
                                     dtype=buffer_action.dtype).reshape(buffer_action.shape)
        super()._store_transition(replay_buffer, buffer_action, new_obs, reward, dones, infos)

    def collect_rollouts(self, env, callback, train_freq, replay_buffer, action_noise=None,
                         learning_starts=0, log_interval=None):
        if self._resume_train_first:
            # The resume point is a rollout end (num_timesteps % train_freq == 0): the
            # uninterrupted run performed this rollout's gradient update right after the saved
            # step, before collecting the next step. Perform it now, inside learn() after
            # _setup_learn, exactly as SB3's learn loop would have.
            self._resume_train_first = False
            gs = self.gradient_steps if self.gradient_steps >= 0 else train_freq.frequency
            if gs > 0:
                self.train(batch_size=self.batch_size, gradient_steps=gs)
        if self._resume_align:
            train_freq = TrainFreq(self._resume_align, TrainFrequencyUnit.STEP)
            self._resume_align = None
        return super().collect_rollouts(env, callback, train_freq, replay_buffer,
                                        action_noise=action_noise,
                                        learning_starts=learning_starts,
                                        log_interval=log_interval)

    def train(self, gradient_steps: int, batch_size: int = 100) -> None:
        # identical to rl/masked_dqn.py MaskedDQN.train except mask_from_obs (5 actions)
        for _ in range(gradient_steps):
            if self.replay_buffer.size() < batch_size:
                return
            rd = self.replay_buffer.sample(batch_size, env=self._vec_normalize_env)
            with th.no_grad():
                next_q = self.q_net_target(rd.next_observations)
                if self.design == "v2":
                    nm = self.replay_buffer.last_next_masks
                else:
                    nm = mask_from_obs(rd.next_observations.float())
                next_q = next_q.clone()
                next_q[nm < 0.5] = float("-inf")
                next_q_max, _ = next_q.max(dim=1)
                next_q_max = th.where(th.isinf(next_q_max), th.zeros_like(next_q_max), next_q_max)
                target_q = rd.rewards.flatten() + (1 - rd.dones.flatten()) * self.gamma * next_q_max
            current_q = self.q_net(rd.observations)
            taken = current_q.gather(1, rd.actions.long().flatten().unsqueeze(1)).squeeze(1)
            loss = th.nn.functional.smooth_l1_loss(taken, target_q)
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
                for p, tp in zip(self.q_net.parameters(), self.q_net_target.parameters()):
                    tp.data.copy_(self.tau * p.data + (1 - self.tau) * tp.data)
