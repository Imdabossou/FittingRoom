"""Inference-only stand-in for SCHP's in-place activated batch norm (a CUDA extension).
In eval mode it is batch norm followed by the activation, which plain PyTorch does on any device."""
import torch
import torch.nn as nn
import torch.nn.functional as F


class InPlaceABNSync(nn.Module):
    def __init__(self, num_features, eps=1e-5, momentum=0.1, affine=True, activation="leaky_relu", slope=0.01):
        super().__init__()
        self.eps, self.momentum, self.activation, self.slope = eps, momentum, activation, slope
        self.weight = nn.Parameter(torch.ones(num_features))
        self.bias = nn.Parameter(torch.zeros(num_features))
        self.register_buffer("running_mean", torch.zeros(num_features))
        self.register_buffer("running_var", torch.ones(num_features))

    def forward(self, x):
        x = F.batch_norm(x, self.running_mean, self.running_var, self.weight, self.bias, False, 0.0, self.eps)
        if self.activation == "leaky_relu":
            return F.leaky_relu(x, negative_slope=self.slope)
        if self.activation == "relu":
            return F.relu(x)
        if self.activation == "elu":
            return F.elu(x)
        return x
