"""CatVTON try-on pipeline, trimmed for this app.

Adapted from CatVTON (Chong et al., ICLR 2025, "Concatenation Is All You Need
for Virtual Try-On with Diffusion Models"). The CatVTON code and weights are
CC BY-NC-SA 4.0: non-commercial use only, share alike.
"""
import inspect

import numpy as np
import torch
from diffusers import AutoencoderKL, DDIMScheduler, UNet2DConditionModel
from diffusers.utils.torch_utils import randn_tensor
from PIL import Image
from safetensors.torch import load_file

from .attn_processor import AttnProcessor2_0, SkipAttnProcessor


def _init_adapter(unet):
    procs = {}
    for name in unet.attn_processors.keys():
        procs[name] = AttnProcessor2_0() if name.endswith("attn1.processor") else SkipAttnProcessor()
    unet.set_attn_processor(procs)


def _attn_modules(unet):
    mods = torch.nn.ModuleList()
    for name, m in unet.named_modules():
        if "attn1" in name:
            mods.append(m)
    return mods


def _to_tensor(img: Image.Image) -> torch.Tensor:
    a = np.asarray(img.convert("RGB"), dtype=np.float32)[None].transpose(0, 3, 1, 2)
    return torch.from_numpy(a) / 127.5 - 1.0


def _mask_tensor(mask: Image.Image) -> torch.Tensor:
    a = (np.asarray(mask.convert("L"), dtype=np.float32) / 255.0 >= 0.5).astype(np.float32)
    return torch.from_numpy(a)[None, None]


def fit_pad(img: Image.Image, size, fill=(255, 255, 255)) -> Image.Image:
    """Resize to fit inside size, keeping aspect, pad with fill."""
    w, h = img.size
    tw, th = size
    s = min(tw / w, th / h)
    nw, nh = max(1, round(w * s)), max(1, round(h * s))
    out = Image.new("RGB", size, fill)
    out.paste(img.convert("RGB").resize((nw, nh), Image.LANCZOS), ((tw - nw) // 2, (th - nh) // 2))
    return out


class CatVTON:
    def __init__(self, base_dir, vae_dir, attn_file, device="cuda", dtype=torch.float16):
        self.device, self.dtype = device, dtype
        self.scheduler = DDIMScheduler.from_pretrained(base_dir, subfolder="scheduler")
        self.vae = AutoencoderKL.from_pretrained(vae_dir, torch_dtype=dtype).to(device)
        self.unet = UNet2DConditionModel.from_pretrained(base_dir, subfolder="unet", torch_dtype=dtype).to(device)
        _init_adapter(self.unet)
        mods = _attn_modules(self.unet)
        sd = load_file(attn_file)
        missing, unexpected = mods.load_state_dict(sd, strict=False)
        # the list also holds each attn1's sub-layers, so many keys are aliases of the same tensor:
        # check every distinct tensor got a value
        state = mods.state_dict(keep_vars=True)
        loaded = {state[k].data_ptr() for k in sd if k in state}
        if unexpected or any(v.data_ptr() not in loaded for v in state.values()):
            raise RuntimeError("attention weights do not match this UNet")

    def _encode(self, x):
        x = x.to(self.device, dtype=self.dtype)
        return self.vae.encode(x).latent_dist.sample() * self.vae.config.scaling_factor

    @torch.no_grad()
    def __call__(self, person: Image.Image, garment: Image.Image, mask: Image.Image,
                 steps=30, guidance=2.5, seed=42, progress=None):
        """person and mask must already be the working size; garment is padded to it."""
        w, h = person.size
        garment = fit_pad(garment, (w, h))
        image = _to_tensor(person).to(self.device, self.dtype)
        m = _mask_tensor(mask).to(self.device, self.dtype)
        masked_latent = self._encode(image * (m < 0.5))
        cond_latent = self._encode(_to_tensor(garment))
        mask_latent = torch.nn.functional.interpolate(m, size=masked_latent.shape[-2:], mode="nearest")
        del image, m
        dim = -2
        masked_cat = torch.cat([masked_latent, cond_latent], dim=dim)
        mask_cat = torch.cat([mask_latent, torch.zeros_like(mask_latent)], dim=dim)
        gen = torch.Generator(device=self.device).manual_seed(seed)
        latents = randn_tensor(masked_cat.shape, generator=gen, device=self.device, dtype=self.dtype)
        self.scheduler.set_timesteps(steps, device=self.device)
        latents = latents * self.scheduler.init_noise_sigma
        cfg = guidance > 1.0
        if cfg:
            masked_cat = torch.cat([torch.cat([masked_latent, torch.zeros_like(cond_latent)], dim=dim), masked_cat])
            mask_cat = torch.cat([mask_cat] * 2)
        extra = {}
        params = inspect.signature(self.scheduler.step).parameters
        if "eta" in params:
            extra["eta"] = 1.0
        if "generator" in params:
            extra["generator"] = gen
        ts = self.scheduler.timesteps
        for i, t in enumerate(ts):
            inp = torch.cat([latents] * 2) if cfg else latents
            inp = self.scheduler.scale_model_input(inp, t)
            inp = torch.cat([inp, mask_cat, masked_cat], dim=1)
            noise = self.unet(inp, t, encoder_hidden_states=None, return_dict=False)[0]
            if cfg:
                u, c = noise.chunk(2)
                noise = u + guidance * (c - u)
            latents = self.scheduler.step(noise, t, latents, **extra).prev_sample
            if progress:
                progress((i + 1) / len(ts))
        latents = latents.split(latents.shape[dim] // 2, dim=dim)[0]
        img = self.vae.decode(latents / self.vae.config.scaling_factor).sample
        img = ((img / 2 + 0.5).clamp(0, 1)[0].permute(1, 2, 0).float().cpu().numpy() * 255).round().astype(np.uint8)
        return Image.fromarray(img)
