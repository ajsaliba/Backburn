# Model checksums before the long run (2026-12-06)

Recorded 2026-12-06 20:01 by `experiments/20261206-2005_longrun/protect.py record`: SHA-256 of every model and checkpoint
file under `experiments/` (113 files, 3.93 GB). Every file was
set read-only (`attrib +R`). Tonight's new models go into new folders and only read copies of R1's weights.
At every STOP, `protect.py verify` re-hashes them all and the result is written below as an update.

| run | file | MB | SHA-256 |
|---|---|---|---|
| 20261022-0945_ppo_smoke | `experiments/20261022-0945_ppo_smoke/checkpoints/ppo_smoke.zip` | 32.5 | `2b82cc168d198d546b5eee0cebfdbaf861fc40558d101ecfc5f53735c2c9b0db` |
| 20261022-1142_ppo_smoke_p2_base | `experiments/20261022-1142_ppo_smoke_p2_base/checkpoints/ppo_smoke.zip` | 25.8 | `0b1d007b1056345065c53bccdc87efe5912e260d255b6703a75b66e844a6635e` |
| 20261022-1148_ppo_smoke_p2_a_compact | `experiments/20261022-1148_ppo_smoke_p2_a_compact/checkpoints/ppo_smoke.zip` | 21.1 | `1fdc9f3a92ff480e28f22adba231ab3ed0784f7e87ffe6f62037ec366c2e74ae` |
| 20261022-1155_ppo_smoke_p2_b_threads1 | `experiments/20261022-1155_ppo_smoke_p2_b_threads1/checkpoints/ppo_smoke.zip` | 25.8 | `4effebbd273cdb1e39bd9887f8ad2c7fc7bcb7368ab3e25c37ec2b97512f02fa` |
| 20261022-1203_ppo_smoke_p2_b_threads2 | `experiments/20261022-1203_ppo_smoke_p2_b_threads2/checkpoints/ppo_smoke.zip` | 25.8 | `37ddb59438698e22a39912be1f981535137ee87bfa8562767127032d584401ba` |
| 20261022-1209_ppo_smoke_p2_b_threads4 | `experiments/20261022-1209_ppo_smoke_p2_b_threads4/checkpoints/ppo_smoke.zip` | 25.8 | `93c5e1f5d8ee31284f10eba9204692be533407d5cdefb92a50373fcb603f9a63` |
| 20261022-1214_ppo_smoke_p2_c_workers12 | `experiments/20261022-1214_ppo_smoke_p2_c_workers12/checkpoints/ppo_smoke.zip` | 27.2 | `57790ce0c6e696f5100e0e2f2adf064348ecd5aa24dee84639c293a922cd9a7d` |
| 20261022-1220_ppo_smoke_p2_c_workers14 | `experiments/20261022-1220_ppo_smoke_p2_c_workers14/checkpoints/ppo_smoke.zip` | 28.5 | `e324f9a75f16365de827ecbcaca938aadd5870ecd9af488a84ec938179056e14` |
| 20261022-1225_ppo_smoke_p2_d_nsteps512 | `experiments/20261022-1225_ppo_smoke_p2_d_nsteps512/checkpoints/ppo_smoke.zip` | 25.8 | `fadb85a1f211c81ca70b87dbcf79518b39eebc511d01f5a24e88433f762a94f0` |
| 20261022-1237_ppo_smoke_p2_base_rep | `experiments/20261022-1237_ppo_smoke_p2_base_rep/checkpoints/ppo_smoke.zip` | 25.8 | `c68779aa68f7c1916c4c32cfb306cda8014fcf3d9c3b70b39aec92fbc3d7298a` |
| 20261022-1244_ppo_smoke_p2_b_threads4_rep | `experiments/20261022-1244_ppo_smoke_p2_b_threads4_rep/checkpoints/ppo_smoke.zip` | 25.8 | `2a8930e19c6eff01b190aefa5d5008bb97bf982a2d100458f583d89975cf114d` |
| 20261022-1251_ppo_smoke_p2_c_workers14_rep | `experiments/20261022-1251_ppo_smoke_p2_c_workers14_rep/checkpoints/ppo_smoke.zip` | 28.5 | `f59adbc2a7ee3d6e1b9f2b72a9da667215147859bce38c6ab727d1fdb04a3ecc` |
| 20261022-1302_ppo_smoke_p2_combo_compact | `experiments/20261022-1302_ppo_smoke_p2_combo_compact/checkpoints/ppo_smoke.zip` | 22.3 | `528a110ec9f1e9242b9ad2fee47977d2619db4665bc2c018250559cf7544455b` |
| 20261022-1308_ppo_smoke_p2_size128_1 | `experiments/20261022-1308_ppo_smoke_p2_size128_1/checkpoints/ppo_smoke.zip` | 19.2 | `3bb99a11a94813a97ef06e2feb5e2f9718205987056b8fd1655dfff9486a0af2` |
| 20261022-1311_ppo_smoke_p2_size192_1 | `experiments/20261022-1311_ppo_smoke_p2_size192_1/checkpoints/ppo_smoke.zip` | 22.3 | `fdbcdcad4168749a86108698bff4446367cc5609a050717d37eb6fc3b517e56a` |
| 20261022-1316_ppo_smoke_p2_size128_2 | `experiments/20261022-1316_ppo_smoke_p2_size128_2/checkpoints/ppo_smoke.zip` | 19.2 | `8b9c25c0d2b9f56d1b356bcd953ffe6d5004f93692d5cbb33389b28a49690abe` |
| 20261022-1320_ppo_smoke_p2_size192_2 | `experiments/20261022-1320_ppo_smoke_p2_size192_2/checkpoints/ppo_smoke.zip` | 22.3 | `9ead3fc1a4f4b00cec7b852db94bc93373c981aa8a4db93c0131c6970b51b9bf` |
| 20261022-1338_ppo_smoke_p2_final_W128 | `experiments/20261022-1338_ppo_smoke_p2_final_W128/checkpoints/ppo_smoke.zip` | 19.2 | `1d92d43e80e5c4a2a5d47a187871a4ee2cc40a2331b927d9b727781385c1896a` |
| 20261022-1630_ppo_smoke_accept_W192 | `experiments/20261022-1630_ppo_smoke_accept_W192/checkpoints/ppo_smoke.zip` | 22.3 | `ef5e746e695fa277bae0b1c49d75fcc921779defc94e6cca28705ae35c628b98` |
| 20261024-1907_ppo_smoke_accept_W128 | `experiments/20261024-1907_ppo_smoke_accept_W128/checkpoints/ppo_smoke.zip` | 19.2 | `624f98548530532768c5227da021028ffbadee352765b4e02465d291bb2e9908` |
| 20261024-1946_ppo_smoke_speedA | `experiments/20261024-1946_ppo_smoke_speedA/checkpoints/ppo_smoke.zip` | 22.3 | `ec157595dc04f8c3c2a9175c312093a7709d6e414cad7d737b3c0df04234cbb7` |
| 20261024-1951_ppo_smoke_speedB | `experiments/20261024-1951_ppo_smoke_speedB/checkpoints/ppo_smoke.zip` | 22.3 | `d6dea612fa2dd344a0a0ef872d82d33894c697b6fcf71345ab282253bab2d51b` |
| 20261024-1958_ppo_smoke_speedC | `experiments/20261024-1958_ppo_smoke_speedC/checkpoints/ppo_smoke.zip` | 22.3 | `ebb5288f9acb114b9883c6381d86019e18a0077b353d21de2ed77ab50f3ed4a9` |
| 20261024-2004_ppo_smoke_speedA | `experiments/20261024-2004_ppo_smoke_speedA/checkpoints/ppo_smoke.zip` | 22.3 | `585442c3ffe8de360e9fcb00d8516741cb005adb8f0cfbcc7289ad2e4a40eb3f` |
| 20261024-2009_ppo_smoke_speedB | `experiments/20261024-2009_ppo_smoke_speedB/checkpoints/ppo_smoke.zip` | 22.3 | `6bb751280b97b98d17c0e47a4c967c995f0c950988bf6b009b86c7e1eb2fd792` |
| 20261024-2014_ppo_smoke_speedC | `experiments/20261024-2014_ppo_smoke_speedC/checkpoints/ppo_smoke.zip` | 22.3 | `cd5b470a5a19b189c6a6abce6bf93f8f9258ef5ea51ff591cb666631519f7d42` |
| 20261024-2018_ppo_smoke_speedA | `experiments/20261024-2018_ppo_smoke_speedA/checkpoints/ppo_smoke.zip` | 22.3 | `50bcdd5bda396630456c35e6c485a35f3c31075440308b5e515ec7eba68225ca` |
| 20261024-2023_ppo_smoke_speedB | `experiments/20261024-2023_ppo_smoke_speedB/checkpoints/ppo_smoke.zip` | 22.3 | `5a555c762112f89e91d238505326434e31a51180e5d8833216953347d378b210` |
| 20261024-2028_ppo_smoke_speedC | `experiments/20261024-2028_ppo_smoke_speedC/checkpoints/ppo_smoke.zip` | 22.3 | `0fe96e184127923967eb3954b848705bea823ab2918ecbf0a9f0b9840dd82099` |
| 20261024-2035_ppo_smoke_accept_W192 | `experiments/20261024-2035_ppo_smoke_accept_W192/checkpoints/ppo_smoke.zip` | 22.3 | `8e61ebee25f6f8ccd4c2dd2e40166098cad9288d6f954ec5066b41a2bd4f751f` |
| 20261024-2059_ppo_smoke_speedB2 | `experiments/20261024-2059_ppo_smoke_speedB2/checkpoints/ppo_smoke.zip` | 22.3 | `fc6f096636903705fa03944d549e27f7006cd33996a9f8ca12d563994ae5ea5c` |
| 20261024-2104_ppo_smoke_speedC2 | `experiments/20261024-2104_ppo_smoke_speedC2/checkpoints/ppo_smoke.zip` | 22.3 | `5977fb00463b9ec596ecd90695d8ae6f883037df0966bac66f78fd4cb6f22493` |
| 20261024-2109_ppo_smoke_speedB2 | `experiments/20261024-2109_ppo_smoke_speedB2/checkpoints/ppo_smoke.zip` | 22.3 | `84dfcf08b9d2e392f35c13afa726c9609bc3bf0fd60d0a16b961a552090e4a94` |
| 20261024-2114_ppo_smoke_speedC2 | `experiments/20261024-2114_ppo_smoke_speedC2/checkpoints/ppo_smoke.zip` | 22.3 | `5ca56414ee4c7e9afa872df261ebda4bfb0ee9c2e1318c463da0d8f40345851e` |
| 20261024-2118_ppo_smoke_speedB2 | `experiments/20261024-2118_ppo_smoke_speedB2/checkpoints/ppo_smoke.zip` | 22.3 | `df9f911af6f8bf007102a5990d837be98c2581da99877e240299e2961f0adbd2` |
| 20261024-2123_ppo_smoke_speedC2 | `experiments/20261024-2123_ppo_smoke_speedC2/checkpoints/ppo_smoke.zip` | 22.3 | `f27e135fb0f3b58b4e013d7d58113c2ff94fb770e1e26a7abaf397571c5012ce` |
| 20261024-2129_ppo_smoke_accept_W192 | `experiments/20261024-2129_ppo_smoke_accept_W192/checkpoints/ppo_smoke.zip` | 22.3 | `76309bc7ae940d91a7e18fc48a5abbde9f4539362a245f51ebde8d1249acc316` |
| 20261025-1055_ppo_smoke_accept_W192 | `experiments/20261025-1055_ppo_smoke_accept_W192/checkpoints/ppo_smoke.zip` | 22.3 | `cae15527c514d6330a8a646406f03603a99a260b037ee38538cbb3c7695960cd` |
| 20261029-2137_ppo_smoke_accept_W192 | `experiments/20261029-2137_ppo_smoke_accept_W192/checkpoints/ppo_smoke.zip` | 22.3 | `f2e94003db048304f99e64fb24b3a05cd76f8834557cae5e20f286455737e58f` |
| 20261111-2130_ppo_learnability_dryrun | `experiments/20261111-2130_ppo_learnability_dryrun/checkpoints/ppo.zip` | 13.5 | `21f01635b0e9d54493791a17fd2a0013a036be50c8d2e36a37959c1aa02b7500` |
| 20261111-2133_ppo_learnability | `experiments/20261111-2133_ppo_learnability/checkpoints/ppo.zip` | 26.0 | `e1a1e0f7f5ca0bd89f30043c75bce03370dc7fadf09584bcc1afc876bd1a7d8c` |
| 20261111-2219_ppo_smoke_step7_w1 | `experiments/20261111-2219_ppo_smoke_step7_w1/checkpoints/ppo_smoke.zip` | 21.1 | `93045408f1254d7f69044b50226e50b54ee252ac01efb06885ee4311ada24e04` |
| 20261111-2224_ppo_smoke_step7_w8 | `experiments/20261111-2224_ppo_smoke_step7_w8/checkpoints/ppo_smoke.zip` | 26.0 | `d9a4dff2d5d9f9f35aa86c513fae54bec56b2277e6ba628b035cc35c78e34e6d` |
| 20261124-1620_commander_learnability | `experiments/20261124-1620_commander_learnability/model.zip` | 52.5 | `c6d43de3c1c3f3c2a1c16330f6a271728c9af3008189ef898bce4c5f6d84f09a` |
| 20261125-1532_commander (lab run (BC → PPO curriculum, D223)) | `experiments/20261125-1532_commander/checkpoints/calm_500000_steps.zip` | 51.1 | `b432e69ef6f698ebc6815b6f716b38b774a2e0661759122048f5b08241591967` |
| 20261125-1532_commander (lab run (BC → PPO curriculum, D223)) | `experiments/20261125-1532_commander/checkpoints/full_2366240_steps.zip` | 51.1 | `743a82b33b671a7301de9cb5c0eb8fb0f479baf653935beece2fa7d37e87e888` |
| 20261125-1532_commander (lab run (BC → PPO curriculum, D223)) | `experiments/20261125-1532_commander/checkpoints/full_2866240_steps.zip` | 51.1 | `e9cd6844ca52b4739698248522728f814f0b89f6d220287dee5239e63c786af6` |
| 20261125-1532_commander (lab run (BC → PPO curriculum, D223)) | `experiments/20261125-1532_commander/checkpoints/full_3366240_steps.zip` | 51.1 | `4773c1f184afdb062dd108dae6aa3946adba69aa84061aef3dd7ab01c2a58088` |
| 20261125-1532_commander (lab run (BC → PPO curriculum, D223)) | `experiments/20261125-1532_commander/checkpoints/full_3866240_steps.zip` | 51.1 | `387ac6ef0203b90839e270c198876a156d692a2c3c8e0d21bc3b470cd45e1036` |
| 20261125-1532_commander (lab run (BC → PPO curriculum, D223)) | `experiments/20261125-1532_commander/checkpoints/full_4366240_steps.zip` | 51.1 | `67ddd88262c1bf5ea770aa254682cb4c11fdcc49fe14b4631aef547a1262ab08` |
| 20261125-1532_commander (lab run (BC → PPO curriculum, D223)) | `experiments/20261125-1532_commander/checkpoints/full_4866240_steps.zip` | 51.1 | `e724cf8d49b4337e7010aba55eeb10de353448ec458d5ec471759143014030c4` |
| 20261125-1532_commander (lab run (BC → PPO curriculum, D223)) | `experiments/20261125-1532_commander/checkpoints/full_5366240_steps.zip` | 51.1 | `c3d316fc13673d7bedcfb09dd85aac202c9ce54dba3d129be91ce44e2ae334b7` |
| 20261125-1532_commander (lab run (BC → PPO curriculum, D223)) | `experiments/20261125-1532_commander/checkpoints/full_5866240_steps.zip` | 51.1 | `dbb41a50384f16cdb06c9ce3f90fe619fab0335112bf641a49bebc4447ebb429` |
| 20261125-1532_commander (lab run (BC → PPO curriculum, D223)) | `experiments/20261125-1532_commander/checkpoints/windy_1122080_steps.zip` | 51.1 | `b802ed77bf475ca6566a41dca55e219024aa046c3e50cb82f0d3442db499ba3a` |
| 20261125-1532_commander (lab run (BC → PPO curriculum, D223)) | `experiments/20261125-1532_commander/checkpoints/windy_1622080_steps.zip` | 51.1 | `aa8d7b4d34668127c2e64aacda9b07903178f4a43e067c6e21ff00c0c6cd568c` |
| 20261125-1532_commander (lab run (BC → PPO curriculum, D223)) | `experiments/20261125-1532_commander/model.zip` | 51.1 | `a027d4c2056bdf266f59e8b6cffc6137a847997d06e8a1caa5ec73187abf0350` |
| 20261205-1413_phase3_dagger (DAgger clones (phase 3)) | `experiments/20261205-1413_phase3_dagger/fit0/bc.zip` | 15.9 | `ad4c3e17b51ad017e46c3b3cbef1e6cf11b045dd22be4a9b201a923de86cd18c` |
| 20261205-1413_phase3_dagger (DAgger clones (phase 3)) | `experiments/20261205-1413_phase3_dagger/fit1/bc.zip` | 15.9 | `2c54932df3b2f274cdad80b8bad517f86ec779a15ecf07142babf43f944067ed` |
| 20261205-1413_phase3_dagger (DAgger clones (phase 3)) | `experiments/20261205-1413_phase3_dagger/fit2/bc.zip` | 15.9 | `78cfd01fd5657d374aaca3bd75adc3537efa202f9271418733a4f1421117b745` |
| 20261205-1413_phase3_dagger (DAgger clones (phase 3)) | `experiments/20261205-1413_phase3_dagger/fit3/bc.zip` | 15.9 | `1bedb596783250068ff513d6bda9b5c7b4978b33a3656060e35348b922fa7b26` |
| 20261205-1413_phase3_dagger (DAgger clones (phase 3)) | `experiments/20261205-1413_phase3_dagger/fit3_keep2/bc.zip` | 15.9 | `727104dfd57e93f8e74ab99ee8df8b716233813cc7f6dedb79780b08f25d3919` |
| 20261205-1413_phase3_dagger (DAgger clones (phase 3)) | `experiments/20261205-1413_phase3_dagger/fit3_keep4/bc.zip` | 15.9 | `583f857ee97ca286a2c2973d2af458a9940f35b1f2e3bf903b99c28c09d23ea1` |
| 20261205-1545_finetune_R1_smoke | `experiments/20261205-1545_finetune_R1_smoke/anchor_policy.pt` | 14.2 | `e4844a50c9ab37f48d200af4ded375b2763fbe84e59320c9b679d104410d4bef` |
| 20261205-1600_phase2_bc_only | `experiments/20261205-1600_phase2_bc_only/bc_only.zip` | 15.9 | `554dbb35cc86cc4608b7da21062fc8afa9b86092b5cb8be3fb30e7f7df1c47e2` |
| 20261205-1608_finetune_R1_smoke | `experiments/20261205-1608_finetune_R1_smoke/anchor_policy.pt` | 14.2 | `e713af87e27d528d9ceb6fe3c777f63c0157f56e43f1626fef433d1ca97c11ef` |
| 20261205-1608_finetune_R1_smoke | `experiments/20261205-1608_finetune_R1_smoke/checkpoints/ft_10240.zip` | 51.1 | `65809c06eb61f3c5a0cb543f8a0113e4e0a418597cead7c30f2a9fc8a773d5e9` |
| 20261205-1608_finetune_R1_smoke | `experiments/20261205-1608_finetune_R1_smoke/checkpoints/ft_12800.zip` | 51.1 | `acf343e501e78a3117fcdb0d37088cdedb2e36afa415607a28aadd5aca26676c` |
| 20261205-1608_finetune_R1_smoke | `experiments/20261205-1608_finetune_R1_smoke/checkpoints/ft_2560.zip` | 51.1 | `10e61c729f27ed46703f440640e63d4d1a42270fda319bf09fa6cfa91732067a` |
| 20261205-1608_finetune_R1_smoke | `experiments/20261205-1608_finetune_R1_smoke/checkpoints/ft_5120.zip` | 51.1 | `af55344bfdfff6f57b3757c30237aa9a2c29307875934024bdf23665f9ba428f` |
| 20261205-1608_finetune_R1_smoke | `experiments/20261205-1608_finetune_R1_smoke/checkpoints/ft_7680.zip` | 51.1 | `95b56060b029f5baa00622c75fac7413925fc0a73f6393b7833dfa6d0b68f50f` |
| 20261205-1608_finetune_R1_smoke | `experiments/20261205-1608_finetune_R1_smoke/model.zip` | 51.1 | `655d26ddd285357334d4cae9eb4e6f51743ce66e13c9e8263f368e080b5fd95e` |
| 20261205-1700_phase2_bc_refit | `experiments/20261205-1700_phase2_bc_refit/A_keep4_ep8/bc.zip` | 15.9 | `9332c542a9a5e7488249a04a16bf594d93d368289a9e2484807f41106afd0acf` |
| 20261205-1700_phase2_bc_refit | `experiments/20261205-1700_phase2_bc_refit/B_keep4_ep40/bc.zip` | 15.9 | `b69b9ef1dc96a02533ca53fb9e50b3f612fc9a90950d874e65fc6add277258e3` |
| 20261205-1700_phase2_bc_refit | `experiments/20261205-1700_phase2_bc_refit/C_keep0_ep8/bc.zip` | 15.9 | `f06d27b1030f9c7162cee197e98786fb64d659a65d84854274ed834a0b2c1d1f` |
| 20261205-1700_phase2_bc_refit | `experiments/20261205-1700_phase2_bc_refit/D_keep0_ep40/bc.zip` | 15.9 | `1bb529ef359db29023fc4910ed4a6ff5ce8e6a3f1ba0babd0c3d955b68374577` |
| 20261205-1818_finetune_R1 (R1 fine-tune) | `experiments/20261205-1818_finetune_R1/anchor_policy.pt` | 14.2 | `07a731fa404a77eaa82cfd905f8be83798896b828f1419a48f5611e6a8616558` |
| 20261205-1818_finetune_R1 (R1 fine-tune) | `experiments/20261205-1818_finetune_R1/checkpoints/ft_122880.zip` | 51.1 | `5d68bd05b684fdbf818c7d5d9308745a5aaf93ea27e33fc962294ed411a679a1` |
| 20261205-1818_finetune_R1 (R1 fine-tune) | `experiments/20261205-1818_finetune_R1/checkpoints/ft_151040.zip` | 51.1 | `de02603050a08049bd77e2ccb89bf121003e9e64e092cb91b39dfc4a15d1213f` |
| 20261205-1818_finetune_R1 (R1 fine-tune) | `experiments/20261205-1818_finetune_R1/checkpoints/ft_176640.zip` | 51.1 | `d87337cbdc53926be6cb694a6859ff1d1001a55db2c68ed4348196b4ebc2d5f3` |
| 20261205-1818_finetune_R1 (R1 fine-tune) | `experiments/20261205-1818_finetune_R1/checkpoints/ft_197120.zip` | 51.1 | `efb0a1f6209f0ab1e677c360c59eb0413bfcdf9408cfe18ee173ca05d87fe5d7` |
| 20261205-1818_finetune_R1 (R1 fine-tune) | `experiments/20261205-1818_finetune_R1/checkpoints/ft_217600.zip` | 51.1 | `299601a369e5f905e2243640a8b5ac47abf356975889a45eb1d74515b6526923` |
| 20261205-1818_finetune_R1 (R1 fine-tune) | `experiments/20261205-1818_finetune_R1/checkpoints/ft_240640.zip` | 51.1 | `6ec4377f0acc3e19b8bb668cdd9bf80becbdfc11ca1d192ed95d909562957e63` |
| 20261205-1818_finetune_R1 (R1 fine-tune) | `experiments/20261205-1818_finetune_R1/checkpoints/ft_43520.zip` | 51.1 | `713b665349840a044e3e52e8f2b80eff5ab5c5f28924bb016df0f37b890c067e` |
| 20261205-1818_finetune_R1 (R1 fine-tune) | `experiments/20261205-1818_finetune_R1/checkpoints/ft_84480.zip` | 51.1 | `d34d4603ea4c8b73caf7f75568e0e4a76470420f6c780105823cc5b3f1dbb821` |
| 20261205-1818_finetune_R1 (R1 fine-tune) | `experiments/20261205-1818_finetune_R1/model.zip` | 51.1 | `8895295e32d9768e387e437d0061422d4d7b79d8f7e6b399d5c850bcd081dc17` |
| 20261206-0108_finetune_R2 (R2 fine-tune) | `experiments/20261206-0108_finetune_R2/anchor_policy.pt` | 14.2 | `e713af87e27d528d9ceb6fe3c777f63c0157f56e43f1626fef433d1ca97c11ef` |
| 20261206-0108_finetune_R2 (R2 fine-tune) | `experiments/20261206-0108_finetune_R2/checkpoints/ft_112640.zip` | 51.1 | `b2c448e9048e3a6316e3de47c5441a958cc4c00e9f4b1c7686acc7358964e871` |
| 20261206-0108_finetune_R2 (R2 fine-tune) | `experiments/20261206-0108_finetune_R2/checkpoints/ft_138240.zip` | 51.1 | `a8fe1e0cfb510d042a65bbec453a4546dc4bd2815b1334c6d957dfb08f8ccb9c` |
| 20261206-0108_finetune_R2 (R2 fine-tune) | `experiments/20261206-0108_finetune_R2/checkpoints/ft_161280.zip` | 51.1 | `9ca42157ae67c3c07e5d124a2d354bc09cc9afc9374eba6472f0e341b91f6ccf` |
| 20261206-0108_finetune_R2 (R2 fine-tune) | `experiments/20261206-0108_finetune_R2/checkpoints/ft_186880.zip` | 51.1 | `de07e3ca9eda5da5320ba0b9d0a1557a55e8027f60d917d87f604b8986af2f31` |
| 20261206-0108_finetune_R2 (R2 fine-tune) | `experiments/20261206-0108_finetune_R2/checkpoints/ft_212480.zip` | 51.1 | `4bf3948ea9279c88288e41158d8131f59e1e28d50e1154661ba870e8f26e6dea` |
| 20261206-0108_finetune_R2 (R2 fine-tune) | `experiments/20261206-0108_finetune_R2/checkpoints/ft_243200.zip` | 51.1 | `ea6560c64cda8082b3ad22a5de33666aabd702c49425badecbc64c60a8ac3ed5` |
| 20261206-0108_finetune_R2 (R2 fine-tune) | `experiments/20261206-0108_finetune_R2/checkpoints/ft_28160.zip` | 51.1 | `f9274f0001375cdeb50c228958932ebc2b261c0fbf4ff346f5a4731a8f912871` |
| 20261206-0108_finetune_R2 (R2 fine-tune) | `experiments/20261206-0108_finetune_R2/checkpoints/ft_56320.zip` | 51.1 | `d9a66243ad6b84e5c9edbf399702e0c6c4d41249eb0fa522e304a80bb281d773` |
| 20261206-0108_finetune_R2 (R2 fine-tune) | `experiments/20261206-0108_finetune_R2/checkpoints/ft_84480.zip` | 51.1 | `cd6d42153b6e655a37eea65d86d7958a92491437c5d2c831fbffc8b9ada4e7ce` |
| 20261206-0108_finetune_R2 (R2 fine-tune) | `experiments/20261206-0108_finetune_R2/model.zip` | 51.1 | `303ca72d0ae898518d4e1a591a50b4cdeeee9bf432c80d7f6122ecb0f0113fda` |
| 20261206-1310_lei (PPO-LEI round 1: D1 (distilled)) | `experiments/20261206-1310_lei/checkpoints/r1_distilled.zip` | 51.1 | `4c65649836fe963c027fcc761c3cd10f52c2e61d1f67f773c13813a2cc86bb7b` |
| 20261206-1330_lei_smoke | `experiments/20261206-1330_lei_smoke/checkpoints/r1_distilled.zip` | 51.1 | `6bf518cb3a95aeabad70b859dd38e118c967f9875af6d774cd2d39cd94281c1e` |
| 20261206-1348_lei_smoke_r1_ppo | `experiments/20261206-1348_lei_smoke_r1_ppo/anchor_policy.pt` | 14.2 | `8bad3e735f7842ccba1ea1356940c1a33dcd54bf9c642293508ffca0e126485f` |
| 20261206-1348_lei_smoke_r1_ppo | `experiments/20261206-1348_lei_smoke_r1_ppo/checkpoints/ft_2560.zip` | 51.1 | `042bedb01b5d49fb825a925e9aafefb6224e683f97d01f501d5e1ac178eb8fb9` |
| 20261206-1348_lei_smoke_r1_ppo | `experiments/20261206-1348_lei_smoke_r1_ppo/checkpoints/ft_7680.zip` | 51.1 | `ed72d4be6767976d1862d664c5374618c8caf1813fbf08950ed1f276e5aa72c9` |
| 20261206-1348_lei_smoke_r1_ppo | `experiments/20261206-1348_lei_smoke_r1_ppo/model.zip` | 51.1 | `a57a7a8a161aaf6e0a924863eb4ee4c5c97ccbb16c87ea7615de1e92470f812c` |
| 20261206-1402_lei_smoke_r1_ppo | `experiments/20261206-1402_lei_smoke_r1_ppo/anchor_policy.pt` | 14.2 | `c082262f02e3272003deb82f1d4185d749bd4b28a9f445b616a05939c708a38b` |
| 20261206-1402_lei_smoke_r1_ppo | `experiments/20261206-1402_lei_smoke_r1_ppo/checkpoints/ft_2560.zip` | 51.1 | `9a5cd4e2a19b7b5f4c61e05af197334d2f7d0dbf5aaa888c03edd820b3c45cd1` |
| 20261206-1402_lei_smoke_r1_ppo | `experiments/20261206-1402_lei_smoke_r1_ppo/checkpoints/ft_7680.zip` | 51.1 | `8ca346ace11d39a7ad41b277ec3db9e48677e63d84250303dea2a805aadaa40b` |
| 20261206-1402_lei_smoke_r1_ppo | `experiments/20261206-1402_lei_smoke_r1_ppo/model.zip` | 51.1 | `4a4c217e4af41055cc8ae6604b26b1ec625afac8c2d93d4498ed2fe8cb2c4839` |
| 20261206-1410_lei_smoke3 | `experiments/20261206-1410_lei_smoke3/checkpoints/r1_distilled.zip` | 51.1 | `fda10b4e7a08c0f641d021effec31f62a4e54e7b51749c1853b1943504e1fe98` |
| 20261206-1531_lei_r1_ppo (PPO-LEI round 1: M1 (PPO)) | `experiments/20261206-1531_lei_r1_ppo/anchor_policy.pt` | 14.2 | `58cfa9abebac5343a018f66d3241ad8c5240bcaa0ed70220a6421fb820ef6375` |
| 20261206-1531_lei_r1_ppo (PPO-LEI round 1: M1 (PPO)) | `experiments/20261206-1531_lei_r1_ppo/checkpoints/ft_110080.zip` | 51.1 | `a7049d1ed8443866f31459af3d0487971ee35270c17eb3a7b7178aca4aa4b7b5` |
| 20261206-1531_lei_r1_ppo (PPO-LEI round 1: M1 (PPO)) | `experiments/20261206-1531_lei_r1_ppo/checkpoints/ft_161280.zip` | 51.1 | `fe616223be6088eaf188376e05ea3456068e0ddf7c55dd4f0528c41f8b1ce935` |
| 20261206-1531_lei_r1_ppo (PPO-LEI round 1: M1 (PPO)) | `experiments/20261206-1531_lei_r1_ppo/checkpoints/ft_217600.zip` | 51.1 | `d8a21625eb43b5c73f6973202fbf978a9286f05becdeeaa86cf9b920cff3eca1` |
| 20261206-1531_lei_r1_ppo (PPO-LEI round 1: M1 (PPO)) | `experiments/20261206-1531_lei_r1_ppo/checkpoints/ft_53760.zip` | 51.1 | `b8e9b9398927a9d1d82371c4fac8c0f0664592b5dcbc95f57b936b49a0017475` |
| 20261206-1531_lei_r1_ppo (PPO-LEI round 1: M1 (PPO)) | `experiments/20261206-1531_lei_r1_ppo/model.zip` | 51.1 | `a0a597504c788d2989883338a1e13c7e9d5b1db4dce052e014a0015f132f4530` |

## Update 2026-12-06 20:01: verify (right after record)

113 files: **unchanged**.

## Update 2026-12-06 20:19: verify (STOP after GATE A)

113 files: **unchanged**.

## Update 2026-12-06 22:25: verify (STOP after U1b)

113 files: **unchanged**.

## Update 2026-12-07 09:24: verify

113 files: **unchanged**.

## Update 2026-12-07 12:42: verify

113 files: **unchanged**.

## Update 2026-12-07: two models made after the 113-file list

U1b and the long run B's best checkpoint were trained after the list above was recorded (2026-12-06 20:01), so
`protect.py verify` does not cover them. Hashed today with `sha256sum`; both files are read-only, and both hashes match
their copies in `dist/final_models_2026-12-07_b.zip` (zip README) and `TEST2_RULES_2026-12-07.md`.

| run | file | MB | SHA-256 |
|---|---|---|---|
| 20261206-2145_unitnet_U1b_imitation | `experiments/20261206-2145_unitnet_U1b_imitation/model.zip` | 25.1 | `3c6f55e1d3abed013707eaa8b3183162e58df5abf25329bdba10a9c802ef5300` |
| 20261207-0333_longrun_B_ppo | `experiments/20261207-0333_longrun_B_ppo/checkpoints/ft_84480.zip` | 43.1 | `43725890f0be797435d44120b3042155352dbea2f636777eb10e73dbcba52977` |
