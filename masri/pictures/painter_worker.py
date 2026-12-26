"""Makes one picture at a time with Bonsai Image 4B (ternary), in its own process and environment.

The three parts of the model are loaded one after another, never together, so 8 GB is enough.
Only the packed file format is handled here; the model code comes from mflux (MIT).
"""
import faulthandler
import gc
import json
import os
import sys
import time
from pathlib import Path


def _check(expected, given, part):
    missing, extra = sorted(set(expected) - set(given)), sorted(set(given) - set(expected))
    wrong = [k for k in set(expected) & set(given) if tuple(expected[k].shape) != tuple(given[k].shape)]
    if missing or extra or wrong:
        raise RuntimeError(f"{part}: missing {missing[:4]}, unknown {extra[:4]}, wrong shape {wrong[:4]}")


def _fill(module, weights, part):
    from mlx.utils import tree_flatten, tree_unflatten
    _check(dict(tree_flatten(module.parameters())), weights, part)
    module.update(tree_unflatten(list(weights.items())))


def load_text_encoder(folder, overrides):
    import mlx.core as mx
    import mlx.nn as nn
    from mlx.utils import tree_flatten, tree_unflatten
    from mflux.models.flux2.model.flux2_text_encoder.qwen3_text_encoder import Qwen3TextEncoder

    quantization = json.loads((folder / "config.json").read_text())["quantization"]
    raw = {k.removeprefix("model."): v for k, v in mx.load(str(folder / "model.safetensors")).items()
           if k.startswith("model.")}
    encoder = Qwen3TextEncoder(**overrides)
    nn.quantize(encoder, class_predicate=lambda path, m: f"{path}.scales" in raw, **quantization)
    expected = dict(tree_flatten(encoder.parameters()))
    # Position tables are computed by the code and are not part of the file.
    expected = {k: v for k, v in expected.items() if k in raw or "rotary" not in k}
    _check(expected, {k: v for k, v in raw.items() if k in expected}, "text encoder")
    encoder.update(tree_unflatten([(k, v) for k, v in raw.items() if k in expected]))
    return encoder


def load_transformer(folder, overrides):
    import mlx.core as mx
    import mlx.nn as nn
    from mflux.models.flux2.model.flux2_transformer.transformer import Flux2Transformer

    settings = json.loads((folder / "quantization_config.json").read_text())
    names = {}
    for key, value in mx.load(str(folder / "diffusion_pytorch_model.safetensors")).items():
        name = key.replace(".to_out.0.", ".to_out.").replace("time_guidance_embed.timestep_embedder.", "time_guidance_embed.")
        names[name] = value if value.dtype == mx.uint32 else value.astype(mx.bfloat16)
    model = Flux2Transformer(**overrides)
    nn.quantize(model, bits=settings["bits"], group_size=settings["group_size"],
                class_predicate=lambda path, m: f"{path}.scales" in names)
    _fill(model, names, "picture model")
    return model


def load_decoder(root):
    from mflux.models.common.vae.block_decoder import VAEBlockDecoder
    from mflux.models.common.weights.loading.loaded_weights import LoadedWeights, MetaData
    from mflux.models.common.weights.loading.weight_applier import WeightApplier
    from mflux.models.common.weights.loading.weight_loader import WeightLoader
    from mflux.models.flux2.model.flux2_vae.vae import Flux2VAE
    from mflux.models.flux2.weights.flux2_weight_definition import Flux2KleinWeightDefinition

    part = next(c for c in Flux2KleinWeightDefinition.get_components() if c.name == "vae")
    weights = WeightLoader._load_component(root, part)[0]
    vae = Flux2VAE()
    vae.decode_mode = VAEBlockDecoder.LOW_MEMORY
    WeightApplier.apply_and_quantize(
        weights=LoadedWeights(components={"vae": weights}, meta_data=MetaData(quantization_level=None, mflux_version=None)),
        quantize_arg=None, weight_definition=Flux2KleinWeightDefinition, models={"vae": vae})
    return vae


def paint(root, prompt, width, height, seed, out, progress, steps=4):
    import mlx.core as mx
    import numpy as np
    from mflux.models.common.config.config import Config
    from mflux.models.common.config.model_config import ModelConfig
    from mflux.models.common.tokenizer import TokenizerLoader
    from mflux.models.flux2.latent_creator.flux2_latent_creator import Flux2LatentCreator
    from mflux.models.flux2.model.flux2_text_encoder.prompt_encoder import Flux2PromptEncoder
    from mflux.models.flux2.weights.flux2_weight_definition import Flux2KleinWeightDefinition
    from PIL import Image

    def release():
        gc.collect()
        mx.clear_cache()

    kind = ModelConfig.flux2_klein_4b()
    config = Config(model_config=kind, num_inference_steps=steps, height=height, width=width, guidance=1.0,
                    scheduler="flow_match_euler_discrete")

    progress(0.05, "text")
    tokenizer = TokenizerLoader.load_all(definitions=Flux2KleinWeightDefinition.get_tokenizers(), model_path=str(root))["qwen3"]
    used = int(tokenizer.tokenize(prompt=prompt, max_length=512).attention_mask.sum())
    length = next(n for n in (32, 64, 128, 256, 512) if n >= min(used, 512))
    encoder = load_text_encoder(root / "text_encoder-mlx-4bit", kind.text_encoder_overrides)
    embeds, text_ids = Flux2PromptEncoder.encode_prompt(
        prompt=prompt, tokenizer=tokenizer, text_encoder=encoder, num_images_per_prompt=1,
        max_sequence_length=length, text_encoder_out_layers=(9, 18, 27))
    mx.eval(embeds, text_ids)
    del encoder
    release()

    progress(0.25, "load")
    model = load_transformer(root / "transformer-packed-mflux", kind.transformer_overrides)
    latents, ids, rows, columns = Flux2LatentCreator.prepare_packed_latents(seed=seed, height=height, width=width, batch_size=1)
    for t in config.time_steps:
        progress(0.35 + 0.5 * t / steps, "draw")
        noise = model(hidden_states=latents, encoder_hidden_states=embeds, timestep=config.scheduler.timesteps[t],
                      img_ids=ids, txt_ids=text_ids, guidance=None)
        latents = config.scheduler.step(noise=noise, timestep=t, latents=latents, sigmas=config.scheduler.sigmas)
        mx.eval(latents)
    del model
    release()

    progress(0.88, "finish")
    vae = load_decoder(root)
    packed = latents.reshape(1, rows, columns, latents.shape[-1]).transpose(0, 3, 1, 2)
    pixels = vae.decode_packed_latents(packed)
    pixels = np.array(mx.clip(pixels.astype(mx.float32) / 2 + 0.5, 0, 1)).reshape(3, height, width).transpose(1, 2, 0)
    if not np.isfinite(pixels).all() or pixels.std() < 0.01:
        raise RuntimeError("The model returned an empty picture.")
    Image.fromarray((pixels * 255).round().astype("uint8")).save(out, "JPEG", quality=95)


def main():
    faulthandler.enable()
    os.environ["HF_HUB_OFFLINE"] = "1"
    answers = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)
    job = json.loads(sys.stdin.readline())

    def answer(**data):
        answers.write(json.dumps(data) + "\n")
        answers.flush()

    began = time.perf_counter()
    paint(Path(job["model"]), job["prompt"], job["width"], job["height"], job["seed"], job["out"],
          lambda fraction, stage: answer(fraction=fraction, stage=stage))
    import mlx.core as mx
    print(f"{job['width']}x{job['height']} in {time.perf_counter() - began:.1f}s, "
          f"peak memory {mx.get_peak_memory() / 1e9:.2f} GB", flush=True)
    answer(done=True)


if __name__ == "__main__":
    main()
