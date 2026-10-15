# Final models (selected)

Selected stage-1/stage-2 checkpoints + baselines. Filenames carry the run id
(`<variant>_s<seed>_<original_checkpoint_name>`); baselines keep their original names.
sha256 match rl/results/MODEL_HASHES.md. PROVISIONAL: tram_length_m=33; V3/V4 w_tram is a
hypothetical passenger-equivalent, not Antalya occupancy data.

| stage | variant | seed | ckpt step | file | sha256 |
|---|---|---|---|---|---|
| stage1 | V1 | 0 | 170000 | V1_s0_ck_170000_steps.zip | b02584cde627356d9fa5ec02cc817bb961a3230ba1cf3570b4ddb590f3486709 |
| stage1 | V1 | 1 | 110000 | V1_s1_ck_110000_steps.zip | 05a1760c2176d7d8c38c54522d5a947156b921cc8375006d2d7f58e140c2da92 |
| stage1 | V1 | 2 | 200000 | V1_s2_ck_200000_steps.zip | d4c102be6acd91b45cddddcbd1dfb46680ccc19fca02cf828095e7d7ec7b865a |
| stage1 | V2 | 0 | 40000 | V2_s0_ck_40000_steps.zip | 31b074d5e471562f937fd38901a06e4f4b93ffc92b80f7564d44ce7d6f527de3 |
| stage1 | V2 | 1 | 50000 | V2_s1_ck_50000_steps.zip | e11038c60b8b2015a242151aa09c4479e37396448efa8fa9e56c5200cb1da3f9 |
| stage1 | V2 | 2 | 150000 | V2_s2_ck_150000_steps.zip | 998ed6a3e33ae5daac3177591a63ffc16575fe3ed8cccd2c4e53e3c08890652f |
| stage1 | V3 | 0 | 80000 | V3_s0_ck_80000_steps.zip | 0323cc88017bcc41905f08225eea8b785cfc6c5e0aa68b6964c7debfec7ffdea |
| stage1 | V3 | 1 | 40000 | V3_s1_ck_40000_steps.zip | 099cf08204dc788026051433a92c6c2c23f8ebaa82eb72bfbcb63ad4ef2f85c8 |
| stage2 | V2mg40 | 0 | 190000 | V2mg40_s0_ck_190000_steps.zip | 8f9337906839b0b3fb32bed392b129e7d7ffede0d6412d681899e02ea831b6e6 |
| stage2 | V2mg40 | 1 | 190000 | V2mg40_s1_ck_190000_steps.zip | 912ada061d0caf5b1ebc467a3a94b4af9b02488fa8b01bf4d2f3f0c02f030e09 |
| stage2 | V2mg40 | 2 | 10000 | V2mg40_s2_ck_10000_steps.zip | 3859c49e4adebc2286fc5830e346ef5fe77e88e110b10b8680d92e3c54f5c4c1 |
| stage2 | V4a | 0 | 90000 | V4a_s0_ck_90000_steps.zip | 50ede9c9e3d1c8bcac02cf32b484fe7a3d80cc98244aedabeae8f79e309f2bae |
| stage2 | V4a | 1 | 130000 | V4a_s1_ck_130000_steps.zip | 0ae0d2a6ca0adce12362ebbf6d7158736e0f665372b146d07637e25c783744a9 |
| stage2 | V4a | 2 | 30000 | V4a_s2_ck_30000_steps.zip | 25eaeaf2c06fbde39e917aef847f32bd9d4d28b41882f29a9a12842cdf1b8aa8 |
| stage2 | V4b | 0 | 20000 | V4b_s0_ck_20000_steps.zip | a97e55e91f8598c19784b9ca151ec54df0dafac6ab2223156e018bffa562493b |
| stage2 | V4b | 1 | 20000 | V4b_s1_ck_20000_steps.zip | b756a469d222f0105b133b0def47fab237be67bddbb3abd0a2cd4e86b4c87672 |
| stage2 | V4b | 2 | 30000 | V4b_s2_ck_30000_steps.zip | 5ff6a6d541f17e7db7ca296f83240659d985df3cf05cdd01e6b8b1eda079185d |
| baseline | dqn_domain_random_s1 | - | 200000 | dqn_domain_random_s1.zip | f891d23b8d75fd8db22ed9c4d490ac8684a76051d9ccc622a4a1d3dc61b0ddb3 |
| baseline | dqn_target_tls_v2_seed0 | - | 100000 | dqn_target_tls_v2_seed0.zip | f027968389495fd87d6fe7678245f0c6fa20f83e1a3d1d6ee1d1649e4825e8f8 |

| stage3 | V3mg60 | 0 | 40000 | V3mg60_s0_ck_40000.zip | c14732bd1d477ea8fb2e635110db55b5d777e36236836e283dd34445c0594019 |
| stage3 | V3mg60 | 1 | 10000 | V3mg60_s1_ck_10000.zip | 5389c9e9fb276816e6d32a7f299c1aab5ebf6a7de0860d6d8f234984d37ba9e4 |
| stage3 | V3mg60 | 2 | 10000 | V3mg60_s2_ck_10000.zip | 806cdc8df253fb030544f1adb9cd84b936e881954e9af60bc078ca28c0fd9fac |
| stage3 | V3mg40 | 0 | 40000 | V3mg40_s0_ck_40000.zip | d6b0801f12f0f50022623b38922f029d6f02a4bb1e04bd97f232993d71bb710c |
| stage3 | V3mg40 | 1 | 130000 | V3mg40_s1_ck_130000.zip | 34f418d2ee07bfae28e701d1bfa03932c24e0260a7b14655a92effffda9d8461 |
| stage3 | V3mg40 | 2 | 160000 | V3mg40_s2_ck_160000.zip | 935886deb8b4812cfaae598eb7bb6ac1586caab22a175317a359539431da88e7 |

| stage3b | V3bmg60 | 0 | 200000 | V3bmg60_s0_ck_200000.zip | 7a42656b8b5a92d5bb31511005969c83a0d116a001615e0d5b1931455e572c4e |
| stage3b | V3bmg60 | 1 | 130000 | V3bmg60_s1_ck_130000.zip | 6aa348d2fdf62db0cd0b353bd2eb0e3dbb6652c2c5121eb2b5083250cffbbc50 |
| stage3b | V3bmg60 | 2 | 40000 | V3bmg60_s2_ck_40000.zip | 0379a1803cb238bc377ad529686dd3156ff83b0566c75b34621a8c802713d6c0 |
| stage3b | V3bmg40 | 0 | 190000 | V3bmg40_s0_ck_190000.zip | 9167e2bdb935a1a97da445322a6d177f646dfc9babc472b1bf138d9697237ab4 |
| stage3b | V3bmg40 | 1 | 200000 | V3bmg40_s1_ck_200000.zip | 13de8b964188df6da49cd19b1e1aa0772c793ed7fa8a73c8428e10793cdeb721 |
| stage3b | V3bmg40 | 2 | 180000 | V3bmg40_s2_ck_180000.zip | ae90e057250e154e93aafe3000bf7f7ef7511d019e47beaddde5a7c2c2b7c0b3 |

| stage4 | V4mg60 | 0 | 180000 | V4mg60_s0_ck_180000.zip | c23fc8bd9111db181cbeb56457b25d766c6e15cf96865679e82283675eabae83 |
| stage4 | V4mg60 | 1 | 70000 | V4mg60_s1_ck_70000.zip | 3a2f8569adc0713f1dd91f7fd6588559d22a259ae4848558e1d441cb62d0dd11 |
| stage4 | V4mg60 | 2 | 170000 | V4mg60_s2_ck_170000.zip | 1b4c5cb47dd0f290843307bac1e47d3b95ad3436de5e1c1a38aa02efe621ea48 |
| stage4 | V4mg40 | 0 | 180000 | V4mg40_s0_ck_180000.zip | 0264665b4df5f7199500f067dec07b96c9a7aa0defabe3b4febde04d4d01739a |
| stage4 | V4mg40 | 1 | 170000 | V4mg40_s1_ck_170000.zip | f1272d4995e9f82d7e11f0bdcd541d15d8979be343f36ea09b76f05bebd59d11 |
| stage4 | V4mg40 | 2 | 190000 | V4mg40_s2_ck_190000.zip | 07a8b3837e51b2f76b929211ed238380b901a969cf51685f3d89a28e3d3e74a6 |

| stage | variant | seed | ckpt step | file | sha256 |
|---|---|---|---|---|---|
| allred_b | V3bAR_mg60 | 0 | 200000 | V3bAR_mg60_s0.zip | a41b27859dc08028f503438d93439223c25c05b5f83dc17ce6f9a27a0d6d9c97 |
| allred_b | V3bAR_mg60 | 1 | 200000 | V3bAR_mg60_s1.zip | d87e1130e2c90e2128b147be6744074ae257058ba8d9786c9c3442514836bf8c |
| allred_b | V3bAR_mg60 | 2 | 200000 | V3bAR_mg60_s2.zip | 2eb07808fdd366d5a57100fafc4c33a626a7d97644f4f831044d3df4bb9f7096 |
| allred_b | V3bAR_mg60 | 3 | 200000 | V3bAR_mg60_s3.zip | fac901fe2856f9f2dc7fe2e3a048fc9312ab2816b5b306b62ddbffce098b8196 |
| allred_b | V3bAR_mg60 | 4 | 200000 | V3bAR_mg60_s4.zip | 8904e55d58a6d7e42de84b51fed547319b088ba5cf4227341a11f10b73a68979 |
| allred_b | V3bAR_mg40 | 0 | 200000 | V3bAR_mg40_s0.zip | 6115015114359137f9e571b06bfc41a79b623f9e3909b96d67632e65424f0a44 |
| allred_b | V3bAR_mg40 | 1 | 200000 | V3bAR_mg40_s1.zip | 4da8273a8c0ab7d95145b67c911f44c5f41635b7e3f22c273431787864233094 |
| allred_b | V3bAR_mg40 | 2 | 200000 | V3bAR_mg40_s2.zip | df8418db8421a1b07f4a90dcd82f14930c9c4f8ea9da6979bab2151b12441088 |
| allred_b | V3bAR_mg40 | 3 | 200000 | V3bAR_mg40_s3.zip | cb0a5d37ec982c25b84d8ff454c52ac1149decaae4f9800b3d6a5b1c2caf8878 |
| allred_b | V3bAR_mg40 | 4 | 200000 | V3bAR_mg40_s4.zip | c0921daf6c1020422aaa9a3fffc815ab9d30b88e31adf9b0dcf140af4866bc12 |

Backup: `~/blinding-lights-model-backup/allred_b_20261014/` (10 × final.zip + SHA256SUMS.txt).

| stage | variant | seed | ckpt step | file | sha256 |
|---|---|---|---|---|---|
| allred_c | V3bARC_mg60 | 0 | 200000 | V3bARC_mg60_s0.zip | 632c6bde4e6056253819d4024f142c2ebea6a47deee2676695c419f738921109 |
| allred_c | V3bARC_mg60 | 1 | 200000 | V3bARC_mg60_s1.zip | 9ed6558550d34e4f92f70b582f56a4c6e006090dc71f2dc4adbbd12198d7c8d2 |
| allred_c | V3bARC_mg60 | 2 | 200000 | V3bARC_mg60_s2.zip | 019b9ec22cae1dba9f3558516fb4684d7761ad8a662c0d3ebb976eb2f6cec8e4 |
| allred_c | V3bARC_mg60 | 3 | 200000 | V3bARC_mg60_s3.zip | 226634092ad988a2f8d755234b33e699e831333a2ec36023a5f8c4ff477aa615 |
| allred_c | V3bARC_mg60 | 4 | 200000 | V3bARC_mg60_s4.zip | a04ea6a445cf40b34ce664554af95d67ed894df33a05ec727ffa9880e086ea8b |
| allred_c | V3bARC_mg40 | 0 | 200000 | V3bARC_mg40_s0.zip | 7b894fb2bb489b4b11b4a59719c6555175fdb6b1152b90a1aebecb78113b2303 |
| allred_c | V3bARC_mg40 | 1 | 200000 | V3bARC_mg40_s1.zip | 9da0f7a6d48151515bc466676e585d2366167581d316831fbe8b6da6db6f821a |
| allred_c | V3bARC_mg40 | 2 | 200000 | V3bARC_mg40_s2.zip | 8179b9006f972dc4814abd71eff2e00fbf958b183c9a47074007f07735172f5b |
| allred_c | V3bARC_mg40 | 3 | 200000 | V3bARC_mg40_s3.zip | 50b4ef5d8b223d041cdceff0fd1824f94c3a5f3399d1461b4498e32d3a7a8152 |
| allred_c | V3bARC_mg40 | 4 | 200000 | V3bARC_mg40_s4.zip | 7f4492ccc068ef6cd0a27ad790c14a11dace22c2cb3f8baab412e1fc15f26e5f |

Backup: `~/blinding-lights-model-backup/allred_c_20261015/` (10 × final.zip + SHA256SUMS.txt).

| stage | variant | w | mg | seed | file | sha256 |
|---|---|---|---|---|---|---|
| study_d | V3bD | 10 | 60 | 0 | V3bD_w10_mg60_s0.zip | e75c7e7be33fede28cccecc0fd7ebbe36ce72b8d5ce7ce6803a4ece28883d13d |
| study_d | V3bD | 10 | 60 | 1 | V3bD_w10_mg60_s1.zip | f9811c28e72f62fa1ad412e417a0474593b8ef9c2665893f89863a33c22c9099 |
| study_d | V3bD | 10 | 60 | 2 | V3bD_w10_mg60_s2.zip | f6243c0f855b75556df8992ee348ed5410b1207643f2b83c8d89d2f872b3750d |
| study_d | V3bD | 10 | 60 | 3 | V3bD_w10_mg60_s3.zip | 1f680c346ba0634518fef1b7b68f7e096689ebc13b0f86a0d78ff332d735761d |
| study_d | V3bD | 10 | 60 | 4 | V3bD_w10_mg60_s4.zip | 8cf7410c076c1c95f064ece0f7dc5b2535c069a40744ea20ac803ff5f2b98e67 |
| study_d | V3bD | 10 | 40 | 0 | V3bD_w10_mg40_s0.zip | 698402c811102d4b90fad1beaa91b965f997d907837d3aef9028de45422afb19 |
| study_d | V3bD | 10 | 40 | 1 | V3bD_w10_mg40_s1.zip | 2d62beebb197a73a35765b84411c2f5d5d8cfd32ca33130a38286829a7e2b25d |
| study_d | V3bD | 10 | 40 | 2 | V3bD_w10_mg40_s2.zip | ad554c39906cc7ddabf8c2dbe0580d51d507f56d5180f69155e419c640fe760d |
| study_d | V3bD | 10 | 40 | 3 | V3bD_w10_mg40_s3.zip | 1f0864083a0625b886ae8cae350c84be1c547905b19997bdb6c1f3f4bba631de |
| study_d | V3bD | 10 | 40 | 4 | V3bD_w10_mg40_s4.zip | f35a488e2bf7ef6d01c44ef539bb0f7e80c15aa16f40791accedf3f14fb14c67 |
| study_d | V3bD | 30 | 60 | 0 | V3bD_w30_mg60_s0.zip | cc9ce77bc9a8006f0e626a6ab3a33af0ff29c14ca7ab53f24bf0d5c9bd04d0c2 |
| study_d | V3bD | 30 | 60 | 1 | V3bD_w30_mg60_s1.zip | c87769f111fa80e5f986720ae84d4ddea3938dc84ba2f9bfd02d01bfd7019213 |
| study_d | V3bD | 30 | 60 | 2 | V3bD_w30_mg60_s2.zip | ce1d79da4cae5c3329103bec13d19e169ad729456e3c6727f096fcc62161bd5a |
| study_d | V3bD | 30 | 60 | 3 | V3bD_w30_mg60_s3.zip | d3e0f0a8945c9c2cdb786202c67059b8e2998c428b69d2d1ec782a0f47bc1db0 |
| study_d | V3bD | 30 | 60 | 4 | V3bD_w30_mg60_s4.zip | ca364f740f5033fbc08c7c0731c38c048216b070cef72153e02957542725f24f |
| study_d | V3bD | 30 | 40 | 0 | V3bD_w30_mg40_s0.zip | f47920892d316ec24b22a4fe391954b084a5f6aedf115b0b1ddccc1a81fdc3f1 |
| study_d | V3bD | 30 | 40 | 1 | V3bD_w30_mg40_s1.zip | cbf0e98da0d60b16094cffe5310abd3a766c53bc3bb02f32bbe6e042b70c20b5 |
| study_d | V3bD | 30 | 40 | 2 | V3bD_w30_mg40_s2.zip | d2327dffd96983761a8c31a5eaf9321c657ccc353c44189e1bf46474b1bd6b7d |
| study_d | V3bD | 30 | 40 | 3 | V3bD_w30_mg40_s3.zip | d8393ae4dc5c3268052390ed7339763b443b687de3f82a272673b4cecc7cf0d9 |
| study_d | V3bD | 30 | 40 | 4 | V3bD_w30_mg40_s4.zip | 3d2be716e17eb37496c63afd661c146e8440e4786cc19870d7340d5e8ab3efa9 |
| study_d | V3bD | 100 | 60 | 0 | V3bD_w100_mg60_s0.zip | cce46bc1aeaa0fd2fe5e883d09397502d09249688d61308d52bb76988ffa7487 |
| study_d | V3bD | 100 | 60 | 1 | V3bD_w100_mg60_s1.zip | 2cf03e577f2e54f15b448aed8b9a830f68870f6564440e94d7b5255ee983907f |
| study_d | V3bD | 100 | 60 | 2 | V3bD_w100_mg60_s2.zip | 01c4992577d3fb337c119e54950d12b1edfa09192b69b0c4ee63f6d65ca97878 |
| study_d | V3bD | 100 | 60 | 3 | V3bD_w100_mg60_s3.zip | 2ae5a6188b2e951050a55235477b49ca98c803892870f04d9776471c385aff9b |
| study_d | V3bD | 100 | 60 | 4 | V3bD_w100_mg60_s4.zip | 83a98a9225ee890d32513422bd22d4df8d343b4642ae118a321f84c2b0f8703a |
| study_d | V3bD | 100 | 40 | 0 | V3bD_w100_mg40_s0.zip | 60a776c27438785bc9569fdc4aaf148e5375ea228844bcf7da35101730b3acbc |
| study_d | V3bD | 100 | 40 | 1 | V3bD_w100_mg40_s1.zip | 406d549fca7dcc74dd473499c9fdf97f1765c1284e26bf32a659e091c33b2309 |
| study_d | V3bD | 100 | 40 | 2 | V3bD_w100_mg40_s2.zip | bb69596f87f8d8d8ee3262a0adc4134956826ca5445978792c5f47edb11d5a22 |
| study_d | V3bD | 100 | 40 | 3 | V3bD_w100_mg40_s3.zip | 087bac66d16672838781aae1ccccf1b78d7cacb20c75689772af47625f56baff |
| study_d | V3bD | 100 | 40 | 4 | V3bD_w100_mg40_s4.zip | 0088b8b85ea28259c87a2d40794b5eda04d74f9a8fa444fbc3a38126de88a619 |

Backup: `~/blinding-lights-model-backup/study_d_20261016/` (30 × final.zip + SHA256SUMS).
