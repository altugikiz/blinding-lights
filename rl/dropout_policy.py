"""
Custom DQN policy with dropout regularization.

post_linear_modules in create_mlp passes feature_dim to the constructor
(intended for BatchNorm/LayerNorm), so nn.Dropout cannot be injected that way.
Instead we build the q_net manually: alternate Linear → Dropout → ReLU layers.
"""

from typing import Any

import torch.nn as nn

from stable_baselines3.common.torch_layers import create_mlp
from stable_baselines3.dqn.policies import DQNPolicy, QNetwork


class DroppedQNetwork(QNetwork):
    def __init__(self, observation_space, action_space, features_extractor,
                 features_dim, net_arch=None, activation_fn=nn.ReLU,
                 normalize_images=True, dropout_rate: float = 0.1):
        self.dropout_rate = dropout_rate
        super().__init__(observation_space, action_space, features_extractor,
                         features_dim, net_arch=net_arch, activation_fn=activation_fn,
                         normalize_images=normalize_images)
        # Rebuild q_net manually with dropout after each hidden layer
        if net_arch is None:
            net_arch = [64, 64]
        action_dim = int(self.action_space.n)
        dims = [self.features_dim] + list(net_arch)
        layers = []
        for i in range(len(dims) - 1):
            layers.append(nn.Linear(dims[i], dims[i + 1]))
            layers.append(nn.Dropout(p=dropout_rate))
            layers.append(activation_fn())
        layers.append(nn.Linear(dims[-1], action_dim))
        self.q_net = nn.Sequential(*layers)

    def _get_constructor_parameters(self) -> dict[str, Any]:
        data = super()._get_constructor_parameters()
        data["dropout_rate"] = self.dropout_rate
        return data


class DropoutDQNPolicy(DQNPolicy):
    def __init__(self, *args, dropout_rate: float = 0.1, **kwargs):
        self.dropout_rate = dropout_rate   # must be set before super().__init__ → make_q_net
        super().__init__(*args, **kwargs)

    def make_q_net(self) -> DroppedQNetwork:
        net_args = self._update_features_extractor(self.net_args, features_extractor=None)
        net_args["dropout_rate"] = self.dropout_rate
        return DroppedQNetwork(**net_args).to(self.device)

    def _get_constructor_parameters(self) -> dict[str, Any]:
        data = super()._get_constructor_parameters()
        data["dropout_rate"] = self.dropout_rate
        return data
