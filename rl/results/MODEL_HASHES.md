# Model hashes (stage 1) — provenance

Hashes are sha256 of the model .zip. Stage-1 runs were trained from git commit
**cab8a8e** (launcher committed; `train_stage1.py` state at launch), via
`rl/launch_stage1.sh` on 2026-09-29. Hyperparameters = those of
`dqn_domain_random_s1` (see `rl/configs/PROTOCOL.md`). PROVISIONAL: tram_length_m=33
unverified; V3 w_tram=50 is a hypothetical passenger-equivalent, not occupancy data.

## Baseline (pre-stage-1)

| model | sha256 | config | seed | git commit | total steps |
|---|---|---|---|---|---|
| dqn_domain_random_s1.zip | f891d23b8d75fd8db22ed9c4d490ac8684a76051d9ccc622a4a1d3dc61b0ddb3 | train_domain_random.py (warm-start dqn_target_tls_v2_seed0) | 1 | pre-stage-1 (see repo history) | 200000 (+100k pretrain) |

## Selected stage-1 checkpoints (validation rule, PROTOCOL.md Q1)

| run | selected checkpoint | sha256 | config | seed | git commit | total steps |
|---|---|---|---|---|---|---|
| V1_s0 | ck_170000_steps.zip | b02584cde627356d9fa5ec02cc817bb961a3230ba1cf3570b4ddb590f3486709 | configs/train_v1.yaml | 0 | cab8a8e | 170000 |
| V1_s1 | ck_110000_steps.zip | 05a1760c2176d7d8c38c54522d5a947156b921cc8375006d2d7f58e140c2da92 | configs/train_v1.yaml | 1 | cab8a8e | 110000 |
| V1_s2 | ck_200000_steps.zip | d4c102be6acd91b45cddddcbd1dfb46680ccc19fca02cf828095e7d7ec7b865a | configs/train_v1.yaml | 2 | cab8a8e | 200000 |
| V2_s0 | ck_40000_steps.zip  | 31b074d5e471562f937fd38901a06e4f4b93ffc92b80f7564d44ce7d6f527de3 | configs/train_v2.yaml (T_max=60) | 0 | cab8a8e | 40000 |
| V2_s1 | ck_50000_steps.zip  | e11038c60b8b2015a242151aa09c4479e37396448efa8fa9e56c5200cb1da3f9 | configs/train_v2.yaml (T_max=60) | 1 | cab8a8e | 50000 |
| V2_s2 | ck_150000_steps.zip | 998ed6a3e33ae5daac3177591a63ffc16575fe3ed8cccd2c4e53e3c08890652f | configs/train_v2.yaml (T_max=60) | 2 | cab8a8e | 150000 |
| V3_s0 | ck_80000_steps.zip  | 0323cc88017bcc41905f08225eea8b785cfc6c5e0aa68b6964c7debfec7ffdea | configs/train_v3.yaml (w_tram=50) | 0 | cab8a8e | 80000 |
| V3_s1 | ck_40000_steps.zip  | 099cf08204dc788026051433a92c6c2c23f8ebaa82eb72bfbcb63ad4ef2f85c8 | configs/train_v3.yaml (w_tram=50) | 1 | cab8a8e | 40000 |
| V3_s2 | (none — NO zero-gridlock checkpoint; NOT selected) | — | configs/train_v3.yaml (w_tram=50) | 2 | cab8a8e | — |

## Final checkpoints (200k) — all 9 runs

| run | final.zip sha256 | config | seed | git commit | total steps |
|---|---|---|---|---|---|
| V1_s0 | 9fdc61bcd617a5091e306c08f16a25b06a71c4a7fcf179d3db47f59938b8439a | configs/train_v1.yaml | 0 | cab8a8e | 200000 |
| V1_s1 | 0e0abe984e3e5cbb7612ac0c2c0c9cfd1ed6a6318c1a237e484f647ee47009f9 | configs/train_v1.yaml | 1 | cab8a8e | 200000 |
| V1_s2 | f32fcbad27e5a6d5bb2a50c11178ab214ed5fa063da40104b4785b4dad044d2b | configs/train_v1.yaml | 2 | cab8a8e | 200000 |
| V2_s0 | 66703979d7a067dfe98aba7c71ba04d7ae5d2d845e97b1cd7e63cbe17b8bdeee | configs/train_v2.yaml (T_max=60) | 0 | cab8a8e | 200000 |
| V2_s1 | 576279acb4b5a494a7d292d47bda6cde5f62d0c2c6bbabc48c12d977efef8bb2 | configs/train_v2.yaml (T_max=60) | 1 | cab8a8e | 200000 |
| V2_s2 | 197ed7a276edee0246037e4c6a0892173a5b108d15fd7cd53dca843e9feb2579 | configs/train_v2.yaml (T_max=60) | 2 | cab8a8e | 200000 |
| V3_s0 | 602cf8733ecf354d5998e9afb82c1dcfef9a2c1cad16badc0f51563d6c58901a | configs/train_v3.yaml (w_tram=50) | 0 | cab8a8e | 200000 |
| V3_s1 | 701ceffb74ba71cbf6abb9401bbc79b3435c35acef333c58bfa23fde9f46446e | configs/train_v3.yaml (w_tram=50) | 1 | cab8a8e | 200000 |
| V3_s2 | bd08f343c7ce37f0f1bd178fab033b3dc3f4d6266e91a0c8f663de0a30978bba | configs/train_v3.yaml (w_tram=50) | 2 | cab8a8e | 200000 |
