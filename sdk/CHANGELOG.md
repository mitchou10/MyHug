# Changelog

## [0.42.0](https://github.com/mitchou10/MyHug/compare/sdk-v0.41.0...sdk-v0.42.0) (2026-12-11)


### Features

* **models:** a model can declare the new tasks and say it makes an image, a sound or a video ([89c0836](https://github.com/mitchou10/MyHug/commit/89c0836a2015fa7ce70a9f07460b3eafe0ede80f))
* **models:** a version says which annotation it was trained on, and the annotation lists them ([d4af1f9](https://github.com/mitchou10/MyHug/commit/d4af1f9476c1d0ed6aade8b9f62adc2c0532bcc9))
* **sdk:** a preannotator can write the text of a row, and a model for a pair is tested end to end ([5c3123b](https://github.com/mitchou10/MyHug/commit/5c3123bdb0257ce7e240006de3ce7c911493f808))


### Bug Fixes

* **backend:** the openapi file does not hold the version of a release, stale at each one ([#327](https://github.com/mitchou10/MyHug/issues/327)) ([19a1d9d](https://github.com/mitchou10/MyHug/commit/19a1d9d7e3aab39fae6ef2dba2a699ce90d08696))
* **backend:** the version of the release in the openapi file ([764e169](https://github.com/mitchou10/MyHug/commit/764e169af01c501ddc461e7847b1c0499cc87ca7))

## [0.41.0](https://github.com/mitchou10/MyHug/compare/sdk-v0.40.0...sdk-v0.41.0) (2026-12-11)


### Features

* **sdk:** task.prefer and an example that judges pairs of answers ([916ebef](https://github.com/mitchou10/MyHug/commit/916ebef7cd45bfcf549906c55b187e7d69eeb357))


### Bug Fixes

* **backend:** lint, types and the openapi version of the preference task ([393bcd1](https://github.com/mitchou10/MyHug/commit/393bcd147433bbdda3827251582537966e42b9ad))

## [0.40.0](https://github.com/mitchou10/MyHug/compare/sdk-v0.39.0...sdk-v0.40.0) (2026-12-10)


### Features

* **annotation:** text to text, write or correct the text a row should give, on the backend ([1b1a04a](https://github.com/mitchou10/MyHug/commit/1b1a04ae2ec0e762aaeb0a0e8fb74aeaa5d18f72))

## [0.39.0](https://github.com/mitchou10/MyHug/compare/sdk-v0.38.0...sdk-v0.39.0) (2026-12-10)


### Features

* **annotation:** rate an image, a sound, a video or a series, on the backend ([8484cae](https://github.com/mitchou10/MyHug/commit/8484cae098d246b1d282513fe74c378a46066c18))
* **annotations:** list every task of every dataset the person can see ([62f12f8](https://github.com/mitchou10/MyHug/commit/62f12f8fe109ca4ce988b2ce74e74beae1039afe))
* **sdk:** a preannotator can rate an image, a sound, a video or a series ([a57d298](https://github.com/mitchou10/MyHug/commit/a57d2983297a377c1e679424b5a9e157314eb4ae))

## [0.38.0](https://github.com/mitchou10/MyHug/compare/sdk-v0.37.0...sdk-v0.38.0) (2026-12-10)


### Features

* **collections:** add, remove, reorder and annotate the items of a collection ([1f20510](https://github.com/mitchou10/MyHug/commit/1f20510b449977b5808136461f37b040c0d71f1a)), closes [#213](https://github.com/mitchou10/MyHug/issues/213)
* **collections:** create, list, read, edit and delete a collection ([71483e0](https://github.com/mitchou10/MyHug/commit/71483e0af6c2c12a6355e9b066bf38a1f1b3355b)), closes [#212](https://github.com/mitchou10/MyHug/issues/212)
* **collections:** like a collection and sort the list by likes ([a649917](https://github.com/mitchou10/MyHug/commit/a649917bdff1d07d3de53a14c98fabb1fe295388)), closes [#214](https://github.com/mitchou10/MyHug/issues/214)
* **sdk:** client.collections, blocking and asyncio ([bee92d4](https://github.com/mitchou10/MyHug/commit/bee92d4b6a306613cbba5413688301653ce9335d)), closes [#216](https://github.com/mitchou10/MyHug/issues/216)

## [0.37.0](https://github.com/mitchou10/MyHug/compare/sdk-v0.36.0...sdk-v0.37.0) (2026-12-10)


### Features

* **inference:** a call to a model waits in a queue and a runtime takes it ([b27cf4a](https://github.com/mitchou10/MyHug/commit/b27cf4aef82b52d6b0e396a98022ecbfcb83fa04)), closes [#270](https://github.com/mitchou10/MyHug/issues/270)
* **inference:** privacy, limits and trust of a model that takes calls ([d5a8518](https://github.com/mitchou10/MyHug/commit/d5a8518b3a5e65f4a94377a56c76eb4c81e39113)), closes [#274](https://github.com/mitchou10/MyHug/issues/274)
* **models:** show a model online and try it through the queue ([ce975d6](https://github.com/mitchou10/MyHug/commit/ce975d63b545e05d2a7e29f5ed4ac5458699e01e)), closes [#273](https://github.com/mitchou10/MyHug/issues/273)
* **sdk:** serve a model, register, take the calls and answer ([a7afe1f](https://github.com/mitchou10/MyHug/commit/a7afe1f3cf74761528a293c8c48a94e1b85811ac)), closes [#272](https://github.com/mitchou10/MyHug/issues/272)

## [0.36.0](https://github.com/mitchou10/MyHug/compare/sdk-v0.35.0...sdk-v0.36.0) (2026-12-09)


### Features

* **models:** a model says it is there and which versions it serves ([16e8acb](https://github.com/mitchou10/MyHug/commit/16e8acbe6bdf42d86bf3ccc1cbe46f1d463548b3)), closes [#269](https://github.com/mitchou10/MyHug/issues/269)
* **models:** aliases of a version (latest, production) ([66d20a5](https://github.com/mitchou10/MyHug/commit/66d20a554b6322c81c350a10b20075bed8ba804e)), closes [#271](https://github.com/mitchou10/MyHug/issues/271)

## [0.35.0](https://github.com/mitchou10/MyHug/compare/sdk-v0.34.0...sdk-v0.35.0) (2026-12-09)


### Features

* **models:** a version says its input, its output and its parameters ([fc8e668](https://github.com/mitchou10/MyHug/commit/fc8e668595998c84e274ad0aa04b4938911353a3))
* **models:** a version says which datasets it was trained on ([f3d839a](https://github.com/mitchou10/MyHug/commit/f3d839acb5d5e6ad7b6ed1af4542944e5ab435d9)), closes [#198](https://github.com/mitchou10/MyHug/issues/198)
* **models:** register the metrics of a version and give it a headline ([9171896](https://github.com/mitchou10/MyHug/commit/9171896c097b2b77115dea79bd0b7da710c49167)), closes [#199](https://github.com/mitchou10/MyHug/issues/199)
* **sdk:** publish a model with its contract, its metrics and its datasets in one call ([a5bcfc1](https://github.com/mitchou10/MyHug/commit/a5bcfc122b4f9ea51e62553f5b2d73e6d9d16871)), closes [#200](https://github.com/mitchou10/MyHug/issues/200)

## [0.34.0](https://github.com/mitchou10/MyHug/compare/sdk-v0.33.1...sdk-v0.34.0) (2026-12-09)


### Features

* **sdk:** the interface to write a trainer and run it ([0f47136](https://github.com/mitchou10/MyHug/commit/0f47136ad9906332e9f8d2ac868761a77d04980b))
* **training:** a queue of training jobs that a registered trainer takes ([39b9fdf](https://github.com/mitchou10/MyHug/commit/39b9fdf9a391d64ee8949f8acf16bec334f34984))
* **training:** a registry of trainers that say what they can train ([83d3c41](https://github.com/mitchou10/MyHug/commit/83d3c41cec380b9c1104aa2360fd8a7f5d6c12ea))
* **training:** give the trainer the rows to learn from through signed addresses ([89762c2](https://github.com/mitchou10/MyHug/commit/89762c2246e76385faa56c215e25b2a8279d8ae2))
* **training:** privacy, limits and trust of a trainer ([389b7ca](https://github.com/mitchou10/MyHug/commit/389b7ca016f9024b7c2f6b77c5e7b6bbe251b723))
* **training:** the result of a training is a version of a model, scored by the platform ([b71985e](https://github.com/mitchou10/MyHug/commit/b71985e5b0b2ddff5bb9730a10ab33ad64b2c2fd))
* **training:** train a model from the app and follow the job ([a5a78da](https://github.com/mitchou10/MyHug/commit/a5a78daf188c4243a60118e941f0506eb0dfeca4))
* **training:** use a trained model to preannotate and train it again ([02bb65b](https://github.com/mitchou10/MyHug/commit/02bb65b4d9b3484d3339cd072eb301b358e9671b))


### Bug Fixes

* **training:** give the schemas of training their own names ([a99f581](https://github.com/mitchou10/MyHug/commit/a99f581fe146b614a065c50f18721b2c3759d9e5))

## [0.33.1](https://github.com/mitchou10/MyHug/compare/sdk-v0.33.0...sdk-v0.33.1) (2026-12-08)


### Bug Fixes

* regenerate openapi.json, the frontend types and the SDK models ([aaaa1b7](https://github.com/mitchou10/MyHug/commit/aaaa1b702d10e4b9b3f6c30c907320dd91487c2a))

## [0.33.0](https://github.com/mitchou10/MyHug/compare/sdk-v0.32.1...sdk-v0.33.0) (2026-12-08)


### Features

* show the version of the backend and of the frontend in the profile ([dd25b3f](https://github.com/mitchou10/MyHug/commit/dd25b3fcbabb22d27eb5a2d4e990ccbef6a6e414))

## [0.32.1](https://github.com/mitchou10/MyHug/compare/sdk-v0.32.0...sdk-v0.32.1) (2026-12-08)


### Code Refactoring

* **models:** remove MLflow, the platform keeps its models itself ([5eaf687](https://github.com/mitchou10/MyHug/commit/5eaf687f9821e1bd5710a1961692e836165f355d)), closes [#196](https://github.com/mitchou10/MyHug/issues/196)

## [0.32.0](https://github.com/mitchou10/MyHug/compare/sdk-v0.31.0...sdk-v0.32.0) (2026-12-08)


### Features

* **preannotation:** proposals for time series ([dc28b01](https://github.com/mitchou10/MyHug/commit/dc28b018d2e26d5df1f4213cf845c2346eb10d2b)), closes [#187](https://github.com/mitchou10/MyHug/issues/187)

## [0.31.0](https://github.com/mitchou10/MyHug/compare/sdk-v0.30.0...sdk-v0.31.0) (2026-12-08)


### Features

* **preannotation:** proposals for the tracking of objects in a video ([f37c8a7](https://github.com/mitchou10/MyHug/commit/f37c8a7745cf3c6a6b360397643ce38f1c1be502)), closes [#186](https://github.com/mitchou10/MyHug/issues/186)

## [0.30.0](https://github.com/mitchou10/MyHug/compare/sdk-v0.29.0...sdk-v0.30.0) (2026-12-08)


### Features

* **preannotation:** interactive proposals of a shape from a click or a box ([4f0956a](https://github.com/mitchou10/MyHug/commit/4f0956a815158179fdad688080474ab5a66e422d)), closes [#171](https://github.com/mitchou10/MyHug/issues/171)

## [0.29.0](https://github.com/mitchou10/MyHug/compare/sdk-v0.28.0...sdk-v0.29.0) (2026-12-08)


### Features

* **preannotation:** proposals for sounds and videos ([4093a9f](https://github.com/mitchou10/MyHug/commit/4093a9fa7369247bd23abb78c2fd4e56238eb21d)), closes [#174](https://github.com/mitchou10/MyHug/issues/174)

## [0.28.0](https://github.com/mitchou10/MyHug/compare/sdk-v0.27.0...sdk-v0.28.0) (2026-12-08)


### Features

* **preannotation:** proposals for the description of the columns of a table ([b8a5d06](https://github.com/mitchou10/MyHug/commit/b8a5d0676311b03d4ecde4bfe7e9b8ffd49b54b6)), closes [#173](https://github.com/mitchou10/MyHug/issues/173)

## [0.27.0](https://github.com/mitchou10/MyHug/compare/sdk-v0.26.0...sdk-v0.27.0) (2026-12-08)


### Features

* **preannotation:** a threshold of confidence and the review ordered by confidence ([d019bc4](https://github.com/mitchou10/MyHug/commit/d019bc44de6a2d001264de1097f9e6ab678cfa8f)), closes [#172](https://github.com/mitchou10/MyHug/issues/172)

## [0.26.0](https://github.com/mitchou10/MyHug/compare/sdk-v0.25.0...sdk-v0.26.0) (2026-12-08)


### Features

* **sdk:** adapters to call a model by family for each kind of task ([8b6e1b2](https://github.com/mitchou10/MyHug/commit/8b6e1b2fdfeb601bd4d9d23ab18960208cc59fdc)), closes [#170](https://github.com/mitchou10/MyHug/issues/170)

## [0.25.0](https://github.com/mitchou10/MyHug/compare/sdk-v0.24.0...sdk-v0.25.0) (2026-12-08)


### Features

* **preannotation:** proposals of shapes and points for images ([acf684e](https://github.com/mitchou10/MyHug/commit/acf684efa04c0dfccaa9f41f243b5e9d89201bb1)), closes [#169](https://github.com/mitchou10/MyHug/issues/169)

## [0.24.0](https://github.com/mitchou10/MyHug/compare/sdk-v0.23.0...sdk-v0.24.0) (2026-12-08)


### Features

* **preannotation:** proposals for images with a simple output ([b22f23a](https://github.com/mitchou10/MyHug/commit/b22f23a6b95c0d41521ce5fae5cec4476ddac48d)), closes [#167](https://github.com/mitchou10/MyHug/issues/167)

## [0.23.0](https://github.com/mitchou10/MyHug/compare/sdk-v0.22.0...sdk-v0.23.0) (2026-12-08)


### Features

* **preannotation:** privacy, limits and trust of a preannotator ([3ececb3](https://github.com/mitchou10/MyHug/commit/3ececb3169b784ace038984578af5415e0da9655))

## [0.22.0](https://github.com/mitchou10/MyHug/compare/sdk-v0.21.0...sdk-v0.22.0) (2026-12-08)


### Features

* **preannotation:** choose a preannotator and follow its run in the annotation space ([7accb18](https://github.com/mitchou10/MyHug/commit/7accb18c2a98edc218a7f46a4e7c222fad42207b))

## [0.21.0](https://github.com/mitchou10/MyHug/compare/sdk-v0.20.0...sdk-v0.21.0) (2026-12-08)


### Features

* **sdk:** the interface to write a preannotator and run it ([35ea18c](https://github.com/mitchou10/MyHug/commit/35ea18c4f4a082227f1efd6f66541c6b7b6f4b5a))

## [0.20.0](https://github.com/mitchou10/MyHug/compare/sdk-v0.19.0...sdk-v0.20.0) (2026-12-08)


### Features

* **preannotation:** a queue of work that a registered preannotator takes ([4043110](https://github.com/mitchou10/MyHug/commit/40431100bcb0559971253f0a6b62947bc4f60837))

## [0.19.0](https://github.com/mitchou10/MyHug/compare/sdk-v0.18.0...sdk-v0.19.0) (2026-12-08)


### Features

* **preannotation:** registry of preannotators that say what they can do ([776ae15](https://github.com/mitchou10/MyHug/commit/776ae15902de58e6510d68e59eb6d4c7a86e9fc4))

## [0.18.0](https://github.com/mitchou10/MyHug/compare/sdk-v0.17.0...sdk-v0.18.0) (2026-12-08)


### Features

* **annotation:** object tracking in video ([e0a1119](https://github.com/mitchou10/MyHug/commit/e0a1119c07b1e565d4c336934709516a844154c0))

## [0.17.0](https://github.com/mitchou10/MyHug/compare/sdk-v0.16.0...sdk-v0.17.0) (2026-12-08)


### Features

* **annotation:** agreement between annotators, review of disagreements and consensus ([bcc55d9](https://github.com/mitchou10/MyHug/commit/bcc55d906edd46d16936c9458c1a33d53af15744))

## [0.16.0](https://github.com/mitchou10/MyHug/compare/sdk-v0.15.0...sdk-v0.16.0) (2026-12-08)


### Features

* **annotation:** regions and tracks on sounds, videos and series ([4c7ad10](https://github.com/mitchou10/MyHug/commit/4c7ad1041aac21353869e5b109d53b969a828f21)), closes [#94](https://github.com/mitchou10/MyHug/issues/94)


### Dependencies

* bump the python group in /sdk with 3 updates ([6f0a9e3](https://github.com/mitchou10/MyHug/commit/6f0a9e39040477abac11c889b134b3446220afe0))
* regenerate the SDK models for the new FastAPI ([9e7c268](https://github.com/mitchou10/MyHug/commit/9e7c2686faad05714e88ecbec244066578c9d4e0))

## [0.15.0](https://github.com/mitchou10/MyHug/compare/sdk-v0.14.0...sdk-v0.15.0) (2026-12-07)


### Features

* **annotation:** audio, video and time series tasks of the answer type ([fea50c0](https://github.com/mitchou10/MyHug/commit/fea50c0c3145b87920f6c5d4043bcb444a105925)), closes [#93](https://github.com/mitchou10/MyHug/issues/93)

## [0.14.0](https://github.com/mitchou10/MyHug/compare/sdk-v0.13.0...sdk-v0.14.0) (2026-12-07)


### Features

* **annotation:** preparation of sounds, videos and series ([72338f0](https://github.com/mitchou10/MyHug/commit/72338f0b2ad55aaecd9df2e6084f3da28776a5a2)), closes [#92](https://github.com/mitchou10/MyHug/issues/92)

## [0.13.0](https://github.com/mitchou10/MyHug/compare/sdk-v0.12.0...sdk-v0.13.0) (2026-12-07)


### Features

* **annotation:** image tasks with geometry ([0fb8ef1](https://github.com/mitchou10/MyHug/commit/0fb8ef1d9301ffcba85241eff2a2a50c087c55f0)), closes [#90](https://github.com/mitchou10/MyHug/issues/90)

## [0.12.0](https://github.com/mitchou10/MyHug/compare/sdk-v0.11.0...sdk-v0.12.0) (2026-12-07)


### Features

* **annotation:** image tasks of the answer type ([513e242](https://github.com/mitchou10/MyHug/commit/513e242939ca9e4df5ac2a91782e61dc40ea386e)), closes [#89](https://github.com/mitchou10/MyHug/issues/89)

## [0.11.0](https://github.com/mitchou10/MyHug/compare/sdk-v0.10.0...sdk-v0.11.0) (2026-12-07)


### Features

* **preannotation:** the frontend and the SDK read the API ([c867c75](https://github.com/mitchou10/MyHug/commit/c867c758fb89f26c5ac7b16b5637166e66d999bb)), closes [#85](https://github.com/mitchou10/MyHug/issues/85)

## [0.10.0](https://github.com/mitchou10/MyHug/compare/sdk-v0.9.0...sdk-v0.10.0) (2026-12-07)


### Features

* **annotation:** review of cells and description of the columns of a table ([abfe44f](https://github.com/mitchou10/MyHug/commit/abfe44f8bcaa3adeacc7619d873829d61acafb59)), closes [#87](https://github.com/mitchou10/MyHug/issues/87) [#88](https://github.com/mitchou10/MyHug/issues/88)
* **preannotation:** proposals, decisions and statistics on the backend ([3a3ac2f](https://github.com/mitchou10/MyHug/commit/3a3ac2fafe6612cc0071aab6974feaca5dee2abf)), closes [#84](https://github.com/mitchou10/MyHug/issues/84)

## [0.9.0](https://github.com/mitchou10/MyHug/compare/sdk-v0.8.0...sdk-v0.9.0) (2026-12-07)


### Features

* **annotation:** tabular tasks, the schema of a dataset, row labels and regression ([398ae4b](https://github.com/mitchou10/MyHug/commit/398ae4bdb20f8c847a4eae5dc32bc9dbaf7cbecf)), closes [#86](https://github.com/mitchou10/MyHug/issues/86)

## [0.8.0](https://github.com/mitchou10/MyHug/compare/sdk-v0.7.1...sdk-v0.8.0) (2026-12-07)


### Features

* **annotation:** extract entities and answer questions on a text ([cd748c4](https://github.com/mitchou10/MyHug/commit/cd748c4ec6d34be10285f82730f0e0d2f0c808aa)), closes [#83](https://github.com/mitchou10/MyHug/issues/83)

## [0.7.1](https://github.com/mitchou10/MyHug/compare/sdk-v0.7.0...sdk-v0.7.1) (2026-12-07)


### Dependencies

* bump the python group in /sdk with 2 updates ([ff48c54](https://github.com/mitchou10/MyHug/commit/ff48c54ffe5f5b37d69a10d7266900f619fc575e))

## [0.7.1-rc](https://github.com/mitchou10/MyHug/compare/sdk-v0.7.0...sdk-v0.7.1-rc) (2026-12-06)


### Dependencies

* bump the python group in /sdk with 2 updates ([0dc6187](https://github.com/mitchou10/MyHug/commit/0dc618756f4cb43fbe9a44c8c53066457ec17080))

## [0.7.0](https://github.com/mitchou10/MyHug/compare/sdk-v0.6.0...sdk-v0.7.0) (2026-11-25)


### Features

* **annotation:** tasks, labels and answers of text classification ([558071d](https://github.com/mitchou10/MyHug/commit/558071d8344846a5adf9623da73676a40d32c4ee)), closes [#81](https://github.com/mitchou10/MyHug/issues/81)

## [0.6.0](https://github.com/mitchou10/MyHug/compare/sdk-v0.5.0...sdk-v0.6.0) (2026-11-25)


### Features

* **worker:** compute the metrics of an evaluation from the predictions ([37d420a](https://github.com/mitchou10/MyHug/commit/37d420ad2c66027c9606b3c49fadce261dc93a0d))

## [0.5.0](https://github.com/mitchou10/MyHug/compare/sdk-v0.4.0...sdk-v0.5.0) (2026-11-25)


### Features

* **models:** evaluate a model from the predictions that are sent ([73a6398](https://github.com/mitchou10/MyHug/commit/73a6398fafe60b09dd1550feac9f0b9397b9e4e5))

## [0.4.0](https://github.com/mitchou10/MyHug/compare/sdk-v0.3.0...sdk-v0.4.0) (2026-11-25)


### Features

* **sdk:** evaluations from code ([07885fc](https://github.com/mitchou10/MyHug/commit/07885fcd50865bbb114fb583f9b1bd3dba7c0442))

## [0.3.0](https://github.com/mitchou10/MyHug/compare/sdk-v0.2.0...sdk-v0.3.0) (2026-11-25)


### Features

* **backend:** store and expose the evaluations of a model ([36181e1](https://github.com/mitchou10/MyHug/commit/36181e18566d4117f220ba90ae170b778e5e825a))

## [0.2.0](https://github.com/mitchou10/MyHug/compare/sdk-v0.1.0...sdk-v0.2.0) (2026-11-25)


### Features

* **backend:** members of a dataset and its Parquet copy to read by ranges ([df2d0cf](https://github.com/mitchou10/MyHug/commit/df2d0cf835f421112c9fd3a3096762f4451d122c))
* **sdk:** datasets and models from code ([d967fa2](https://github.com/mitchou10/MyHug/commit/d967fa2e69d3c552bfa8b3dbb96c098006ccdd9c))

## 0.1.0 (2026-11-25)


### Features

* **sdk:** add the core of the Python SDK ([aa0a9d6](https://github.com/mitchou10/MyHug/commit/aa0a9d699340f17e73aba10206de1ef595b7cd7d))
