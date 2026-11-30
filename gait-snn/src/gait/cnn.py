import torch.nn as nn


class CNN1D(nn.Module):
    # padding solo a sinistra: come la SNN, non vede il futuro
    def __init__(self, n_in, channels=16, kernel=9):
        super().__init__()
        self.net = nn.Sequential(
            nn.ConstantPad1d((kernel - 1, 0), 0.0), nn.Conv1d(n_in, channels, kernel), nn.ReLU(),
            nn.ConstantPad1d((kernel - 1, 0), 0.0), nn.Conv1d(channels, channels, kernel), nn.ReLU(),
            nn.Conv1d(channels, 1, 1),
        )

    def forward(self, x):                      # (B, T, C) -> logit (B, T)
        return self.net(x.transpose(1, 2)).squeeze(1), None
