import snntorch as snn
import torch
import torch.nn as nn
from snntorch import surrogate


class SpikingDetector(nn.Module):
    # due strati LIF; l'uscita è un integratore senza reset letto come logit
    def __init__(self, n_in, hidden=48, beta=0.9, beta_out=0.8, slope=25):
        super().__init__()
        grad = surrogate.fast_sigmoid(slope=slope)
        self.hidden = hidden
        self.fc1 = nn.Linear(n_in, hidden)
        self.lif1 = snn.Leaky(beta=beta, spike_grad=grad)
        self.fc2 = nn.Linear(hidden, hidden)
        self.lif2 = snn.Leaky(beta=beta, spike_grad=grad)
        self.fc3 = nn.Linear(hidden, 1)
        self.readout = snn.Leaky(beta=beta_out, reset_mechanism="none")

    def forward(self, spikes):
        # spikes (B, T, n_in); ritorna logit (B, T) e spike dei due strati nascosti per sequenza (B,)
        B, T, _ = spikes.shape
        dev = spikes.device
        m1 = torch.zeros(B, self.hidden, device=dev)
        m2 = torch.zeros(B, self.hidden, device=dev)
        m3 = torch.zeros(B, 1, device=dev)
        logits, count = [], torch.zeros(B, device=dev)
        for t in range(T):
            s1, m1 = self.lif1(self.fc1(spikes[:, t]), m1)
            s2, m2 = self.lif2(self.fc2(s1), m2)
            _, m3 = self.readout(self.fc3(s2), m3)
            logits.append(m3.squeeze(-1))
            count = count + s1.sum(-1) + s2.sum(-1)
        return torch.stack(logits, dim=1), count
